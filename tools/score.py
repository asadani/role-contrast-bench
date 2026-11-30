"""Deterministic scorer for single-valued field predictions.

A prediction is keyed by (doc_id, slot, field) and is either None (no match) or a span
{"start", "end", "text"}. Scoring rules (spec/GUIDE.md):

- present field: correct when the span equals an accepted gold occurrence exactly
  (strict, offset-level); "value correct" when only the string matches.
- absent field: any prediction is a false match.
- exact-span precision = strict correct / predictions; recall = strict correct / present;
  F1 from both. Ambiguous labels are excluded (none exist in the synthetic splits).
- both roles right across swap: for one family, pair and description, both members are
  strictly correct in base and in swap (four answers).
- worst description: the description slot with the lowest pooled recall; also the lowest
  per-field recall over slots.
Family-level bootstrap (variants resampled together) gives 95% intervals.
"""
import json
import random
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE.parent / "spec" / "fields.json").read_text())
FIELDS = list(SPEC["fields"])
PAIRS = SPEC["contrast_pairs"]
PAIR_OF = {m: k for k, ms in PAIRS.items() for m in ms}
SLOTS = ["d0", "d1", "d2", "d3", "d4", "d5", "d6"]


def load_split(split):
    recs, man = HERE.parent / "data" / f"{split}.jsonl", HERE.parent / "data" / f"{split}_manifest.json"
    docs = {r["doc_id"]: r for r in (json.loads(l) for l in recs.read_text().split("\n") if l.strip())}
    manifest = {e["family_id"]: e for e in json.loads(man.read_text())["families"]}
    return docs, manifest


def query_outcomes(preds, docs, slots, fields=FIELDS):
    """Yield one outcome dict per query."""
    for did, doc in docs.items():
        for slot in slots:
            for f in fields:
                g = doc["fields"][f]
                if g["status"] == "ambiguous":
                    continue
                p = preds.get((did, slot, f))
                gold_spans = {(v["start"], v["end"]) for v in g["values"]}
                gold_texts = {v["text"] for v in g["values"]}
                yield {"doc": did, "family": doc["family_id"], "variant": doc["variant"], "slot": slot, "field": f,
                       "present": g["status"] == "present", "predicted": p is not None,
                       "strict": p is not None and (p["start"], p["end"]) in gold_spans,
                       "value": p is not None and p["text"] in gold_texts}


def summarise(outs):
    pres = [o for o in outs if o["present"]]
    abs_ = [o for o in outs if not o["present"]]
    n_pred = sum(o["predicted"] for o in outs)
    tp = sum(o["strict"] for o in pres)
    prec = tp / n_pred if n_pred else 0.0
    rec = tp / len(pres) if pres else 0.0
    return {"present": len(pres), "strict_correct": tp, "value_correct": sum(o["value"] for o in pres),
            "absent": len(abs_), "absent_fp": sum(o["predicted"] for o in abs_), "predictions": n_pred,
            "precision": prec, "recall": rec, "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
            "fp_rate": (sum(o["predicted"] for o in abs_) / len(abs_)) if abs_ else 0.0}


def swap_both(outs):
    idx = {(o["family"], o["variant"], o["slot"], o["field"]): o["strict"] for o in outs if o["present"]}
    fams = {o["family"] for o in outs}
    slots = {o["slot"] for o in outs}
    res = []
    for fam in fams:
        for slot in slots:
            for kind, (a, b) in PAIRS.items():
                keys = [(fam, v, slot, f) for v in ("base", "swap") for f in (a, b)]
                if all(k in idx for k in keys):
                    res.append(all(idx[k] for k in keys))
    return sum(res), len(res)


def evaluate(preds, split, slots=SLOTS, fields=FIELDS, boot=0, seed=0):
    docs, manifest = load_split(split)
    outs = list(query_outcomes(preds, docs, slots, fields))
    s = summarise(outs)
    s["swap_both"], s["swap_n"] = swap_both(outs)
    per_slot = {sl: summarise([o for o in outs if o["slot"] == sl]) for sl in slots}
    s["per_slot"] = {sl: {k: v[k] for k in ("recall", "fp_rate", "f1")} for sl, v in per_slot.items()}
    s["worst_slot"] = min(slots, key=lambda sl: per_slot[sl]["recall"])
    s["worst_slot_recall"] = per_slot[s["worst_slot"]]["recall"]
    s["worst_slot_fp_rate"] = max(v["fp_rate"] for v in per_slot.values())
    per_field = {}
    for f in fields:
        fo = [o for o in outs if o["field"] == f]
        fs = {sl: summarise([o for o in fo if o["slot"] == sl]) for sl in slots}
        tot = summarise(fo)
        per_field[f] = {"recall": tot["recall"], "fp_rate": tot["fp_rate"],
                        "worst_slot_recall": min(v["recall"] for v in fs.values()),
                        "worst_slot": min(slots, key=lambda sl: fs[sl]["recall"])}
    s["per_field"] = per_field
    # absent false matches by manifest cell (position-shortcut check)
    by_cell = defaultdict(lambda: [0, 0])
    for o in outs:
        if o["present"] or o["field"] not in PAIR_OF or o["variant"] != "absent":
            continue
        cell = manifest[o["family"]]["contrasts"].get(PAIR_OF[o["field"]])
        if not cell or cell["absent_member"] != o["field"]:
            continue
        for key in (f"placement={cell['placement']}", f"duplicate={cell['duplicate']}", f"wording={cell['wording']}"):
            by_cell[key][0] += o["predicted"]
            by_cell[key][1] += 1
    s["absent_fp_by_cell"] = {k: f"{a}/{n}" for k, (a, n) in sorted(by_cell.items())}
    # grounding (PLAN C): on present paired fields, right value vs right occurrence, split by the
    # family's duplicate cell. value - strict = right string found at the wrong place.
    ground = defaultdict(lambda: [0, 0, 0])
    for o in outs:
        if not o["present"] or o["field"] not in PAIR_OF:
            continue
        cell = manifest.get(o["family"], {}).get("contrasts", {}).get(PAIR_OF[o["field"]])
        if not cell:
            continue
        g = ground[f"duplicate={cell['duplicate']}"]
        g[0] += o["strict"]
        g[1] += o["value"]
        g[2] += 1
    s["grounding"] = {k: {"strict": a, "value": b, "n": n} for k, (a, b, n) in sorted(ground.items())}
    if boot:
        rng = random.Random(seed)
        fams = sorted({o["family"] for o in outs})
        by_fam = defaultdict(list)
        for o in outs:
            by_fam[o["family"]].append(o)
        samples = defaultdict(list)
        for _ in range(boot):
            draw = [o for fam in (rng.choice(fams) for _ in fams) for o in by_fam[fam]]
            b = summarise(draw)
            samples["recall"].append(b["recall"])
            samples["fp_rate"].append(b["fp_rate"])
            samples["f1"].append(b["f1"])
        s["ci95"] = {k: (sorted(v)[int(0.025 * boot)], sorted(v)[int(0.975 * boot) - 1]) for k, v in samples.items()}
    return s


def top_span_preds(rows, threshold, score_key="score"):
    """Single-valued selection from cached spans: highest score per field, ties -> earliest."""
    preds = {}
    for r in rows:
        best = {}
        for sp in r["spans"]:
            f = sp["field"]
            if f not in best or (sp[score_key], -sp["start"]) > (best[f][score_key], -best[f]["start"]):
                best[f] = sp
        for f, sp in best.items():
            if sp[score_key] >= threshold:
                preds[(r["doc_id"], r["slot"], f)] = {"start": sp["start"], "end": sp["end"], "text": sp["text"],
                                                      "score": sp[score_key]}
    return preds


def main():
    """Score a predictions file: one JSON object per line with doc_id, slot, field and either
    start/end/text or null fields for "no match". Missing (doc_id, slot, field) keys count as no match."""
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("split", choices=["calibration", "train", "test"])
    ap.add_argument("predictions")
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--slots", nargs="*", default=SLOTS)
    a = ap.parse_args()
    preds = {}
    for l in Path(a.predictions).read_text().split("\n"):
        if l.strip():
            r = json.loads(l)
            if r.get("start") is not None:
                preds[(r["doc_id"], r["slot"], r["field"])] = {"start": r["start"], "end": r["end"], "text": r["text"]}
    s = evaluate(preds, a.split, slots=a.slots, boot=a.boot)
    ci = s.get("ci95", {})
    print(json.dumps({k: s[k] for k in ("recall", "precision", "f1", "fp_rate", "worst_slot", "worst_slot_recall",
                                        "swap_both", "swap_n", "absent_fp", "absent", "grounding")} | {"ci95": ci}, indent=2))


if __name__ == "__main__":
    main()
