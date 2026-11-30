"""Generate a balanced split manifest for offer-letter families.

For each contrast pair, every family gets one cell of the full factorial
    absent member (2) x distractor placement (4) x wording (2) x duplicate (2) = 32 cells,
so 32 families cover each pair's matrix exactly once. Cells are shuffled
independently per pair, so placements are not correlated across pairs.

Usage:
    python3 make_manifest.py --split blind --prefix OLB --seed 1 > blind_manifest.json
"""
import argparse
import itertools
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLACEMENTS = ["header", "body", "list_or_table", "closing"]
WORDING = ["explicit", "implicit"]
DUPLICATE = [True, False]
LENGTH_SHARES = [("short", 0.25), ("medium", 0.45), ("long", 0.30)]


def length_buckets(n, rng):
    counts = [round(n * share) for _, share in LENGTH_SHARES]
    counts[1] += n - sum(counts)  # absorb rounding in the medium bucket
    buckets = [name for (name, _), c in zip(LENGTH_SHARES, counts) for _ in range(c)]
    rng.shuffle(buckets)
    return buckets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", required=True, choices=["calibration", "blind", "confirmation", "train", "synthetic_test"])
    ap.add_argument("--prefix", required=True, help="family ID prefix, e.g. OLB for blind")
    ap.add_argument("--families", type=int, default=32)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()

    pairs = json.loads((HERE.parent / "spec" / "fields.json").read_text())["contrast_pairs"]
    rng = random.Random(args.seed)
    cells = {}
    for kind, members in pairs.items():
        grid = [dict(absent_member=m, placement=p, wording=w, duplicate=d)
                for m, p, w, d in itertools.product(members, PLACEMENTS, WORDING, DUPLICATE)]
        rng.shuffle(grid)
        # Repeat the shuffled grid if more than 32 families are requested.
        cells[kind] = [grid[i % len(grid)] for i in range(args.families)]
    buckets = length_buckets(args.families, rng)

    families = []
    for i in range(args.families):
        families.append({
            "family_id": f"{args.prefix}-{i + 1:03d}",
            "split": args.split,
            "length_bucket": buckets[i],
            "author_id": None,
            "issuer_template": None,
            "source_kind": None,
            "contrasts": {kind: cells[kind][i] for kind in pairs},
        })
    manifest = {
        "schema_version": "0.1-draft",
        "split": args.split,
        "seed": args.seed,
        "families_requested": args.families,
        "balanced": args.families % 32 == 0,
        "families": families,
    }
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
