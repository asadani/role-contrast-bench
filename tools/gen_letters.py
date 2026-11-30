"""Generate offer-letter families (base, swap, absent) from a manifest and a template pool.

Gold labels come from construction: every role placeholder that sits inside a sentence
assigning that role is a gold value, and that sentence (or table row, letterhead, signature
block) is its evidence. Output follows annotation/GUIDE.md and passes annotation/validate.py.

Usage (from next_v2/experiment):
    python3 gen_letters.py --manifest data/calibration_manifest.json --pool pools/g1.json \
        --names g1 --seed 11 --out data/calibration.jsonl
"""
import argparse
import json
import random
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE.parent / "spec" / "fields.json").read_text())
PAIRS = SPEC["contrast_pairs"]
FIELDS = list(SPEC["fields"])
PAIR_OF = {m: k for k, ms in PAIRS.items() for m in ms}
LENGTH = {"short": (40, 149), "medium": (150, 599), "long": (600, 1500)}

FIRST = ("Aarav Aditi Akash Ananya Arjun Asha Bhavna Chetan Deepa Dev Divya Farah Gaurav Gita Harish Isha Jatin Kavya "
         "Kiran Lata Manish Meera Mohan Nandini Naveen Neha Nikhil Pallavi Pooja Pranav Priya Rahul Rekha Rohan Sakshi "
         "Sameer Sanjay Shreya Sunil Tara Tanvi Uday Varun Vidya Yash Zoya Adam Alice Ben Clara Daniel Emma Felix Grace "
         "Henry Iris Jack Julia Leo Lucy Mark Nora Oliver Paula Ravi Sara Tom Vera Omar Lina Hugo Mina").split()
LAST = ("Agarwal Bhatt Chopra Das Desai Fernandes Gill Ghosh Hegde Iyer Jain Joshi Kapoor Khan Kulkarni Menon Mehta "
        "Mishra Nair Pandey Patel Pillai Rao Reddy Saxena Sen Shah Sharma Shetty Singh Sinha Thomas Varma Verma Yadav "
        "Bennett Carter Dawson Ellis Foster Graham Hughes Irving Jensen Keller Lawson Morgan Novak Owens Parker Quinn "
        "Russo Sullivan Turner Walsh Young Abbott Barker Coleman Doyle Fleming Hayes Kerr").split()
ORG_A = ("Northwind Cedar Juniper Harbor Bluepeak Silverline Kestrel Meridian Saffron Banyan Lotus Indigo Granite Orchid "
         "Falcon Monsoon Coral Summit Vertex Riverstone Aurora Ember Quill Maple Tidewater Brightpath Copperleaf Larkspur "
         "Mistral Oakridge Pinnacle Redwood Sandalwood Tamarind Willow Zenith Ashgrove Beacon Crestline Driftwood Elmstead "
         "Fernhill Goldcrest Hollybrook Ironbridge Jasper Kingfisher Lighthouse Moorland Nimbus Olivine Peregrine Quartz "
         "Rosewood Starling Thistle Umber Valley Westbrook Yarrow").split()
ORG_B = ("Analytics Systems Works Labs Technologies Solutions Foods Logistics Retail Health Energy Finserv Media Infra "
         "Consulting Partners Advisory Networks Pharma Textiles").split()
ORG_MID = "Bay Hill Point Gate Bridge Field Stone Park Grove Peak Vale Cross".split()
ORG_REC = "Search Talent Staffing Recruitment Placements Careers HR".split()
SUFFIX = ["Pvt. Ltd.", "Private Limited", "LLP", "Ltd.", "Inc.", ""]
TITLES = ["Senior Data Analyst", "Software Engineer", "Product Manager", "Finance Executive", "Marketing Lead",
          "Operations Manager", "UX Designer", "Business Analyst", "Quality Engineer", "Account Manager"]
TEAMS = ["Analytics", "Platform", "Growth", "Finance", "Marketing", "Operations", "Design", "Strategy", "Quality", "Sales"]
MTITLES = ["Head of Analytics", "Engineering Manager", "Director of Product", "Finance Controller", "VP Marketing",
           "Operations Lead", "Design Lead", "Practice Head"]
STITLES = ["HR Director", "Head of People", "Chief Human Resources Officer", "Talent Director", "Managing Director"]
CITIES_IN = ["Bengaluru", "Pune", "Hyderabad", "Chennai", "Mumbai", "Gurugram", "Noida", "Kochi", "Ahmedabad", "Jaipur"]
CITIES_INTL = ["London", "Manchester", "Dublin", "Singapore", "Toronto", "Austin", "Boston", "Berlin"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]


def half(seq, which):
    """Disjoint name pools: g1 (calibration, train) takes even positions, g2 (test) odd."""
    return seq[0::2] if which == "g1" else seq[1::2]


class Names:
    def __init__(self, which, rng):
        self.rng, self.used = rng, set()
        self.first, self.last = half(FIRST, which), half(LAST, which)
        self.orga = half(ORG_A, which)

    def unique(self, make):
        for _ in range(1000):
            v = make()
            if v not in self.used and not any(v in u or u in v for u in self.used):
                self.used.add(v)
                return v
        raise RuntimeError("name pool exhausted")

    def person(self):
        def make():
            mid = f" {self.rng.choice('ABCDEGHJKLMNPRSTV')}." if self.rng.random() < 0.5 else ""
            return f"{self.rng.choice(self.first)}{mid} {self.rng.choice(self.last)}"
        return self.unique(make)

    def org(self, agency_like=False):
        def make():
            core = self.rng.choice(ORG_REC if agency_like else ORG_B)
            suf = self.rng.choice(SUFFIX)
            mid = f" {self.rng.choice(ORG_MID)}" if self.rng.random() < 0.5 else ""
            return f"{self.rng.choice(self.orga)}{mid} {core}" + (f" {suf}" if suf else "")
        return self.unique(make)


def fmt_date(d, m, y, style):
    return {"dmy": f"{d} {MONTHS[m]} {y}", "dmy_th": f"{d}{'th' if 11 <= d <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d % 10, 'th')} {MONTHS[m]} {y}",
            "mdy": f"{MONTHS[m]} {d}, {y}", "num": f"{d:02d}/{m + 1:02d}/{y}", "abbr": f"{d:02d}-{MONTHS[m][:3]}-{y}"}[style]


def indian(n):
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + parts) + "," + tail


def fmt_amount(n, style):
    if style == "inr_sym":
        return f"₹{indian(n)}"
    if style == "inr_code":
        return f"INR {indian(n)}"
    if style == "rs":
        return f"Rs. {indian(n)}"
    if style == "usd":
        return f"USD {n:,}"
    if style == "gbp":
        return f"£{n:,}"
    raise ValueError(style)


def family_values(rng, names):
    intl = rng.random() < 0.3
    v = {"candidate": names.person(), "hiring_manager": names.person(), "signatory": names.person()}
    v["employer"] = names.org(agency_like=rng.random() < 0.15)
    v["recruitment_agency"] = names.org(agency_like=rng.random() < 0.5)
    aux = {"insurer": names.org(), "inhouse": names.person(), "title": rng.choice(TITLES), "team": rng.choice(TEAMS),
           "mtitle": rng.choice(MTITLES), "stitle": rng.choice(STITLES), "ref": f"HR/{rng.randint(2025, 2027)}/{rng.randint(100, 999)}"}
    v["work_location"] = rng.choice(CITIES_INTL if intl else CITIES_IN)
    style = rng.choice(["dmy", "dmy_th", "mdy", "num", "abbr"])
    y, m = rng.choice([2026, 2027]), rng.randrange(0, 9)
    # letter date < two deadlines (either order) < start date, all in one or two months
    days = rng.sample(range(2, 28), 3)
    d_letter = min(days) - 1 if min(days) > 2 else 1
    aux["letter_date"] = fmt_date(d_letter, m, y, style)
    dl = sorted(days)
    v["acceptance_deadline"], v["document_deadline"] = (fmt_date(dl[0], m, y, style), fmt_date(dl[1], m, y, style)) \
        if rng.random() < 0.5 else (fmt_date(dl[1], m, y, style), fmt_date(dl[0], m, y, style))
    v["start_date"] = fmt_date(rng.randint(1, 28), m + 1, y, style)
    v["_holiday_style"] = style
    astyle = rng.choice(["usd", "gbp"]) if intl else rng.choice(["inr_sym", "inr_code", "rs"])
    unit = 1000 if intl else 5000
    base = rng.randint(30, 200) * (1000 if intl else 25000)
    v["base_salary"] = fmt_amount(base, astyle)
    v["annual_ctc"] = fmt_amount(int(base * rng.uniform(1.12, 1.3)) // unit * unit, astyle)
    a, b = rng.sample(range(4, 40), 2)
    v["joining_bonus"], v["relocation_allowance"] = fmt_amount(a * unit, astyle), fmt_amount(b * unit, astyle)
    return v, aux


class Seg:
    def __init__(self, template, ev=()):
        self.template, self.ev = template, set(ev)


def fill(template, mapping):
    """Return (text, [(name, start, end)]) for a template with {placeholders}."""
    out, spans, pos = [], [], 0
    for m in re.finditer(r"\{(\w+)\}", template):
        out.append(template[pos:m.start()])
        cur = sum(len(x) for x in out)
        val = mapping[m.group(1)]
        out.append(val)
        spans.append((m.group(1), cur, cur + len(val)))
        pos = m.end()
        if val.endswith(".") and template[pos:pos + 1] == ".":
            pos += 1  # "Inc." at the end of a sentence: no doubled full stop
    out.append(template[pos:])
    return "".join(out), spans


def build_layout(rng, pool, cells, bucket):
    """Choose templates once per family; variants reuse the same choices."""
    lay = {"style": {}, "tpl": {}}
    short = bucket == "short"

    def pick(opts):
        # short letters draw from the two shortest options so they can stay under 150 words
        if not short:
            return rng.choice(opts)
        ranked = sorted(opts, key=len)
        return rng.choice([o for o in ranked if len(o) <= len(ranked[0]) * 1.25])
    for kind, (a, b) in PAIRS.items():
        wording = cells[kind]["wording"]
        for role in (a, b):
            opts = pool["role"][role][wording]
            if role == "employer" and wording == "implicit":
                lay["tpl"][role] = (pick(opts["letterhead"]), pick(opts["offer"]))
                lay["style"][role] = "letterhead"
            elif role == "signatory":
                lay["tpl"][role] = pick(opts["closing"])
                lay["style"][role] = "closing"
            else:
                use_list = "list" in opts and rng.random() < 0.35
                lay["style"][role] = "list" if use_list else "body"
                lay["tpl"][role] = pick(opts["list" if use_list else "body"])
        cell = cells[kind]
        lay.setdefault("neutral", {})[kind] = pick(pool["neutral"][kind][cell["placement"]])
        lay.setdefault("filler_absent", {})[cell["absent_member"]] = rng.choice(pool["absent_filler"][cell["absent_member"]])
    u = pool["unpaired"]
    lay["comp_list"] = short or rng.random() < 0.6   # list rows are the most compact form
    lay["dates_list"] = short or rng.random() < 0.3
    for f in ("candidate", "work_location"):
        lay["tpl"][f] = pick(u[f])
    lay["tpl"]["start_date"] = rng.choice(u["start_date_list"] if lay["dates_list"] else u["start_date"])
    for f in ("base_salary", "annual_ctc"):
        lay["tpl"][f] = rng.choice(u[f + "_list"] if lay["comp_list"] else u[f])
    lay["header"] = pick(pool["headers"])
    lay["ref"] = pick(pool["ref_lines"])
    lay["intro"] = pick(pool["intro_neutral"])
    lay["headings"] = {k: pick(v) for k, v in pool["list_headings"].items()}
    lay["onboarding"] = [] if short else rng.sample(pool["onboarding_items"], rng.randint(1, 3))
    lay["inhouse"] = (not short) and rng.random() < 0.5
    lay["accept"] = rng.choice(pool["accept_block"])
    lay["fillers"] = rng.sample(pool["fillers"], len(pool["fillers"]))
    lay["n_fill"] = {"short": 0, "medium": rng.randint(1, 4), "long": rng.randint(9, len(pool["fillers"]))}[bucket]
    lay["body_order"] = rng.sample(["dates", "comp", "manager"], 3)
    lay["inhouse_tpl"] = rng.choice(pool.get("inhouse", ["Your interviews were coordinated by {inhouse} from our Talent Acquisition team."]))
    return lay


def render(variant, base_vals, aux, cells, lay, bucket):
    vals = dict(base_vals)
    present = {r: True for r in FIELDS}
    if variant == "swap":
        for a, b in PAIRS.values():
            vals[a], vals[b] = base_vals[b], base_vals[a]
    elif variant == "absent":
        for kind, cell in cells.items():
            present[cell["absent_member"]] = False
    holders = {kind: base_vals[cell["absent_member"]] for kind, cell in cells.items()}
    show_neutral = {kind: (variant == "absent" or cell["duplicate"]) for kind, cell in cells.items()}

    def role_seg(role):
        return Seg(lay["tpl"][role], ev={role}) if present[role] else None

    def filler_for(role):
        t = lay["filler_absent"].get(role, "")
        return Seg(t) if (not present[role] and t) else None

    def neutral(kind, placement):
        if show_neutral[kind] and cells[kind]["placement"] == placement:
            return Seg(lay["neutral"][kind].replace("{hold}", "{hold_" + kind + "}"))
        return None

    blocks = []  # (joiner, [Seg])
    # header
    hdr = []
    emp_implicit = lay["style"]["employer"] == "letterhead"
    if emp_implicit and present["employer"]:
        hdr.append(Seg(lay["tpl"]["employer"][0], ev={"employer"}))
    hdr.append(Seg(lay["header"]))
    hdr.append(Seg(lay["ref"]))
    hdr += [neutral(k, "header") for k in PAIRS]
    blocks.append(("\n", hdr))
    blocks.append(("\n", [Seg(lay["tpl"]["candidate"], ev={"candidate"})]))
    # intro paragraph
    intro = []
    if emp_implicit:
        intro.append(Seg(lay["tpl"]["employer"][1], ev={"employer"} if present["employer"] else ()))
    else:
        intro.append(Seg(lay["intro"]))
        if lay["style"]["employer"] == "body":
            intro.append(role_seg("employer") or filler_for("employer"))
    if lay["style"]["recruitment_agency"] == "body":
        intro.append(role_seg("recruitment_agency") or filler_for("recruitment_agency"))
    intro.append(Seg(lay["tpl"]["work_location"], ev={"work_location"}))
    blocks.append((" ", intro))
    body = {}
    dates = [] if lay["dates_list"] else [Seg(lay["tpl"]["start_date"], ev={"start_date"})]
    for r in ("acceptance_deadline", "document_deadline"):
        if lay["style"][r] == "body":
            dates.append(role_seg(r) or filler_for(r))
    body["dates"] = dates
    comp = [] if lay["comp_list"] else [Seg(lay["tpl"]["base_salary"], ev={"base_salary"}), Seg(lay["tpl"]["annual_ctc"], ev={"annual_ctc"})]
    for r in ("joining_bonus", "relocation_allowance"):
        if lay["style"][r] == "body":
            comp.append(role_seg(r) or filler_for(r))
    body["comp"] = comp
    mgr = []
    if lay["style"]["hiring_manager"] == "body":
        mgr.append(role_seg("hiring_manager") or filler_for("hiring_manager"))
    if lay["inhouse"]:
        mgr.append(Seg(lay["inhouse_tpl"]))
    body["manager"] = mgr
    paras = [body[k] for k in lay["body_order"]]
    paras = [[s for s in p if s] for p in paras]
    paras = [p for p in paras if p]
    body_neutrals = [neutral(k, "body") for k in PAIRS]
    for i, s in enumerate(x for x in body_neutrals if x):
        paras[i % len(paras)].append(s) if paras else paras.append([s])
    for p in paras:
        blocks.append((" ", p))
    # terms list (explicit list-style roles other than amounts)
    terms = [role_seg(r) for r in ("employer", "recruitment_agency", "hiring_manager", "acceptance_deadline",
                                   "document_deadline") if lay["style"][r] == "list"]
    if lay["dates_list"]:
        terms.insert(0, Seg(lay["tpl"]["start_date"], ev={"start_date"}))
    terms = [s for s in terms if s]
    if terms:
        blocks.append(("\n", [Seg(lay["headings"]["terms"])] + terms))
    comp_rows = []
    if lay["comp_list"]:
        comp_rows += [Seg(lay["tpl"]["base_salary"], ev={"base_salary"})]
    comp_rows += [role_seg(r) for r in ("joining_bonus", "relocation_allowance") if lay["style"][r] == "list"]
    if lay["comp_list"]:
        comp_rows += [Seg(lay["tpl"]["annual_ctc"], ev={"annual_ctc"})]
    amount_list_neutral = neutral("amount", "list_or_table")
    if comp_rows and amount_list_neutral:
        comp_rows.insert(len(comp_rows) - 1, amount_list_neutral)
        amount_list_neutral = None
    comp_rows = [s for s in comp_rows if s]
    if comp_rows:
        blocks.append(("\n", [Seg(lay["headings"]["comp"])] + comp_rows))
    # fillers
    for t in lay["fillers"][:lay["n_fill"]]:
        blocks.append((" ", [Seg(t)]))
    onboard = [Seg("- " + x) for x in lay["onboarding"]]
    for k in ("organisation", "person", "date"):
        n = neutral(k, "list_or_table")
        if n:
            onboard.insert(rng_index(lay, k, len(onboard)), Seg("- " + n.template))
    if amount_list_neutral:
        onboard.append(Seg("- " + amount_list_neutral.template))
    if onboard:
        blocks.append(("\n", [Seg(lay["headings"]["onboarding"])] + onboard))
    # closing
    closing = []
    sig_style_explicit = "{signatory}" in lay["tpl"]["signatory"] and not lay["tpl"]["signatory"].split("\n")[0].endswith(",")
    if present["signatory"]:
        if sig_style_explicit and bucket != "short":
            closing.append(Seg("Yours sincerely,"))
        closing.append(role_seg("signatory"))
    else:
        closing.append(filler_for("signatory") or Seg("Yours sincerely,\nHuman Resources"))
    blocks.append(("\n", closing))
    tail = [neutral(k, "closing") for k in PAIRS]
    tail = [s for s in tail if s]
    if tail:
        blocks.append(("\n", tail))
    if bucket != "short":
        blocks.append(("\n", [Seg(lay["accept"])]))

    mapping = dict(vals, **aux)
    mapping.update({f"hold_{k}": h for k, h in holders.items()})
    text, gold = "", {f: {"status": "present" if present[f] else "absent", "values": [], "evidence": []} for f in FIELDS}
    fills = []
    for bi, (joiner, segs) in enumerate(blocks):
        segs = [s for s in segs if s is not None and s.template != ""]
        if not segs:
            continue
        if text:
            text += "\n\n"
        for si, seg in enumerate(segs):
            if si:
                text += joiner
            start = len(text)
            chunk, spans = fill(seg.template, mapping)
            text += chunk
            for name, s, e in spans:
                fills.append((mapping[name], name))
                if name in seg.ev and present.get(name):
                    gold[name]["values"].append({"text": chunk[s:e], "start": start + s, "end": start + e})
            for role in seg.ev:
                if present.get(role):
                    gold[role]["evidence"].append({"start": start, "end": len(text)})
    for f in FIELDS:
        if not present[f]:
            gold[f]["evidence"] = []
        gold[f]["notes"] = ""
    return text, gold, fills


def rng_index(lay, key, n):
    # deterministic position for list-placed neutral rows (no hash(): it is salted per process)
    return ({"organisation": 0, "person": 1, "date": 2}[key] + len(lay["onboarding"])) % (n + 1)


def check_counts(text, fills):
    from collections import Counter
    expected = Counter(v for v, name in fills if name in FIELDS or name.startswith("hold_"))
    for v, n in expected.items():
        if text.count(v) != n:
            return False
    return True


def make_family(entry, pool, names, rng):
    cells, bucket = entry["contrasts"], entry["length_bucket"]
    for attempt in range(2000):
        snapshot = set(names.used)
        base_vals, aux = family_values(rng, names)
        base_vals.pop("_holiday_style")
        vs = list(base_vals.values())
        if any(a != b and (a in b) for a in vs for b in vs) or len(set(vs)) < len(vs):
            names.used = snapshot  # two fields share a value (e.g. salary == bonus): resample
            continue
        lay = build_layout(rng, pool, cells, bucket)
        docs = {}
        ok = True
        for variant in ("base", "swap", "absent"):
            text, gold, fills = render(variant, base_vals, aux, cells, lay, bucket)
            if not check_counts(text, fills):
                ok = False
                break
            docs[variant] = (text, gold)
        if ok:
            words = len(docs["base"][0].split())
            lo, hi = LENGTH[bucket]
            if lo <= words <= hi:
                entry["names"] = sorted(names.used - snapshot)
                return docs, words
        names.used = snapshot
    raise RuntimeError(f"could not build {entry['family_id']} in bucket {bucket}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--pool", required=True)
    ap.add_argument("--names", choices=["g1", "g2"], required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template-id", required=True, help="issuer_template recorded in the manifest")
    ap.add_argument("--author", required=True)
    ap.add_argument("--exclude", nargs="*", default=[], help="manifests whose names must not be reused")
    args = ap.parse_args()
    pool = json.loads(Path(args.pool).read_text())
    manifest = json.loads(Path(args.manifest).read_text())
    rng = random.Random(args.seed)
    names = Names(args.names, rng)
    for path in args.exclude:
        for e in json.loads(Path(path).read_text())["families"]:
            names.used.update(e.get("names", []))
    lines, words = [], []
    for entry in manifest["families"]:
        docs, w = make_family(entry, pool, names, rng)
        words.append(w)
        for variant, (text, gold) in docs.items():
            lines.append(json.dumps({"doc_id": f"{entry['family_id']}-{variant}", "family_id": entry["family_id"],
                                     "variant": variant, "text": text, "fields": gold}, ensure_ascii=False))
        entry.update(author_id=args.author, issuer_template=args.template_id, source_kind="synthetic",
                     generator=Path(args.pool).name, words=w)
    Path(args.out).write_text("\n".join(lines) + "\n")
    Path(args.manifest).write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {len(lines)} records for {len(words)} families; words min {min(words)} median "
          f"{sorted(words)[len(words) // 2]} max {max(words)}")


if __name__ == "__main__":
    main()
