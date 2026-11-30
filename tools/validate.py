"""Check annotated offer-letter records against the guide and manifests.

Usage:
    python3 validate.py RECORDS.jsonl MANIFEST.json [MANIFEST.json ...]

Errors make the exit status 1. Warnings are printed but do not fail.
Standard library only; runs on Python 3.9+.
"""
import itertools
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
VARIANTS = ("base", "swap", "absent")
STATUSES = ("present", "absent", "ambiguous")
LENGTH_WORDS = {"short": (0, 149), "medium": (150, 599), "long": (600, 10**9)}

errors, warnings = [], []


def err(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def value(rec, field):
    f = rec["fields"].get(field)
    if not f or f["status"] != "present" or not f["values"]:
        return None
    return f["values"][0]["text"]


def check_record(rec, fields):
    did = rec.get("doc_id", "?")
    for key in ("doc_id", "family_id", "variant", "text", "fields"):
        if key not in rec:
            err(f"{did}: missing key {key}")
            return
    if rec["variant"] not in VARIANTS:
        err(f"{did}: unknown variant {rec['variant']}")
    text = rec["text"]
    for name in fields:
        if name not in rec["fields"]:
            err(f"{did}: field {name} not labelled (use status 'absent' if missing)")
    for name, f in rec["fields"].items():
        if name not in fields:
            err(f"{did}: unknown field {name}")
            continue
        if f.get("status") not in STATUSES:
            err(f"{did}/{name}: bad status {f.get('status')}")
            continue
        if f["status"] == "present" and not f.get("values"):
            err(f"{did}/{name}: present but no values")
        if f["status"] == "absent" and f.get("values"):
            err(f"{did}/{name}: absent but has values")
        for v in f.get("values", []):
            if text[v["start"]:v["end"]] != v["text"]:
                err(f"{did}/{name}: offsets {v['start']}:{v['end']} slice "
                    f"{text[v['start']:v['end']]!r}, expected {v['text']!r}")
            inside = any(e["start"] <= v["start"] and v["end"] <= e["end"] for e in f.get("evidence", []))
            if not inside:
                warn(f"{did}/{name}: value {v['text']!r} lies outside its evidence (fine only for alias cases)")
        for e in f.get("evidence", []):
            if not (0 <= e["start"] < e["end"] <= len(text)):
                err(f"{did}/{name}: evidence {e['start']}:{e['end']} out of bounds")
        if f["status"] == "present" and not f.get("evidence"):
            err(f"{did}/{name}: present but no evidence span")


def check_family(fid, docs, entry, pairs):
    if set(docs) != set(VARIANTS):
        err(f"{fid}: variants present {sorted(docs)}, expected {list(VARIANTS)}")
        return
    base, swap, absent = docs["base"], docs["swap"], docs["absent"]
    words = len(base["text"].split())
    lo, hi = LENGTH_WORDS[entry["length_bucket"]]
    if not lo <= words <= hi:
        err(f"{fid}: base has {words} words, manifest bucket {entry['length_bucket']} expects {lo}-{hi}")
    legacy = entry.get("legacy", False)  # converted pilot families: known rule breaks are warnings
    for kind, cell in entry["contrasts"].items():
        a, b = pairs[kind]
        va, vb = value(base, a), value(base, b)
        if va is None or vb is None:
            err(f"{fid}/{kind}: base must have both {a} and {b} present")
            continue
        if (value(swap, a), value(swap, b)) != (vb, va):
            err(f"{fid}/{kind}: swap should exchange {a}/{b}: base ({va!r}, {vb!r}), "
                f"swap ({value(swap, a)!r}, {value(swap, b)!r})")
        gone = cell["absent_member"]
        kept = b if gone == a else a
        holder = va if gone == a else vb
        if absent["fields"][gone]["status"] != "absent":
            err(f"{fid}/{kind}: {gone} should be absent in the absent variant")
        if value(absent, kept) != value(base, kept):
            err(f"{fid}/{kind}: {kept} should be unchanged in the absent variant")
        count = absent["text"].count(holder)
        if count != 1:
            (warn if legacy else err)(f"{fid}/{kind}: former {gone} {holder!r} should appear exactly once "
                                      f"in the absent variant (found {count})")
        dup = base["text"].count(va) > 1 or base["text"].count(vb) > 1
        if dup != cell["duplicate"]:
            err(f"{fid}/{kind}: manifest duplicate={cell['duplicate']} but base text has duplicate={dup}")


def check_balance(entries, pairs):
    by_split = defaultdict(list)
    for e in entries:
        if not e.get("legacy"):  # legacy pilot families were never balanced; their skew is documented
            by_split[e["split"]].append(e)
    for split, fams in by_split.items():
        for kind in pairs:
            cells = Counter((c["absent_member"], c["placement"], c["wording"], c["duplicate"])
                            for c in (f["contrasts"][kind] for f in fams if kind in f["contrasts"]))
            if not cells:
                continue
            members = Counter(k[0] for k in cells.elements())
            placements = Counter((k[0], k[1]) for k in cells.elements())
            if len(set(members.values())) > 1:
                warn(f"{split}/{kind}: absent member counts unbalanced {dict(members)}")
            if len(set(placements.values())) > 1 or len(placements) < 8:
                warn(f"{split}/{kind}: absent member x placement unbalanced {dict(placements)}")


def check_splits(entries):
    family_split, template_split = {}, defaultdict(set)
    for e in entries:
        if e["family_id"] in family_split and family_split[e["family_id"]] != e["split"]:
            err(f"{e['family_id']}: appears in splits {family_split[e['family_id']]} and {e['split']}")
        family_split[e["family_id"]] = e["split"]
        if e.get("issuer_template"):
            template_split[e["issuer_template"]].add(e["split"])
        else:
            warn(f"{e['family_id']}: issuer_template not set")
        if e["split"] in ("blind", "confirmation") and e.get("source_kind") == "synthetic":
            err(f"{e['family_id']}: {e['split']} families must not be synthetic")
    for template, splits in template_split.items():
        if len(splits) > 1:
            err(f"issuer template {template} is shared across splits {sorted(splits)}")


def check_descriptions(spec):
    for name, f in spec["fields"].items():
        written = [d for k, d in f["descriptions"].items() if k not in ("d0", "d1") and d["text"]]
        authors = {d["author"] for d in written}
        if len(written) < 3 or len(authors) < 3:
            warn(f"descriptions/{name}: {len(written)} independent descriptions from {len(authors)} authors; "
                 "need 3 from 3 authors before blind scoring")


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    spec = json.loads((HERE.parent / "spec" / "fields.json").read_text())
    fields, pairs = spec["fields"], spec["contrast_pairs"]
    records = [json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines() if line.strip()]
    entries = list(itertools.chain.from_iterable(
        json.loads(Path(p).read_text())["families"] for p in sys.argv[2:]))
    manifest = {e["family_id"]: e for e in entries}

    ids = Counter(r.get("doc_id") for r in records)
    for did, n in ids.items():
        if n > 1:
            err(f"{did}: duplicate doc_id")
    families = defaultdict(dict)
    for rec in records:
        check_record(rec, fields)
        families[rec["family_id"]][rec["variant"]] = rec
    for fid, docs in families.items():
        if fid not in manifest:
            err(f"{fid}: not in any manifest")
            continue
        check_family(fid, docs, manifest[fid], pairs)
    check_balance(entries, pairs)
    check_splits(entries)
    check_descriptions(spec)

    for w in warnings:
        print("WARN ", w)
    for e in errors:
        print("ERROR", e)
    print(f"{len(records)} records, {len(families)} families, {len(errors)} errors, {len(warnings)} warnings")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
