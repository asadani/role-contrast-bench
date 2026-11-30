#!/bin/bash
# Rebuild the three splits from their manifests and pools, byte-for-byte, then validate.
set -e
cd "$(dirname "$0")"
P=${PYTHON:-python3}
$P tools/gen_letters.py --manifest data/calibration_manifest.json --pool pools/g1.json --names g1 --seed 11 \
  --out data/calibration.jsonl --template-id G1 --author claude-g1
$P tools/gen_letters.py --manifest data/train_manifest.json --pool pools/g1.json --names g1 --seed 21 \
  --out data/train.jsonl --template-id G1-train --author claude-g1 --exclude data/calibration_manifest.json
$P tools/gen_letters.py --manifest data/test_manifest.json --pool pools/g2.json --names g2 --seed 31 \
  --out data/test.jsonl --template-id G2 --author qwen3.5-4b-g2
for s in calibration train test; do $P tools/validate.py data/$s.jsonl data/${s}_manifest.json | tail -1; done
