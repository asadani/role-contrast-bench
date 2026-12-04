# role-contrast-bench

A controlled benchmark for **role-aware extraction with abstention**. Given a document and a field described in plain words ("the organisation that will employ the candidate"), a system must:

- return the span with that role, not a look-alike of the same type;
- return **no match** when only the look-alike is present;
- give the same answer whichever of several wordings describes the field.

Status: **draft** (v0.1, 2026-11-30; reference results updated 2026-12-01). Synthetic offer letters only. A real-document slice is planned. The research behind this benchmark lives in [nlu-regex](https://github.com/asadani/nlu-regex) ([REPORT.md](https://github.com/asadani/nlu-regex/blob/master/next_v2/experiment/REPORT.md)).

Also on Hugging Face: [anujs/role-contrast-offer-letters](https://huggingface.co/datasets/anujs/role-contrast-offer-letters). The reference verifier is [anujs/role-verifier-offer-small](https://huggingface.co/anujs/role-verifier-offer-small).

## What makes it different

Each ingredient has prior work: null scoring (ExtractBench, ExStrucTiny), entity roles (RealKIE), schema paraphrase (SGD-X, RUIE-Bench) and contrast sets (Gardner et al. 2020). What this benchmark adds is the combination, controlled so that shortcuts can be detected:

- **Same-type role pairs:**
  - `employer` ↔ `recruitment_agency`;
  - `hiring_manager` ↔ `signatory`;
  - `acceptance_deadline` ↔ `document_deadline`;
  - `joining_bonus` ↔ `relocation_allowance`;
  - plus five unpaired fields.
- **Contrast families:** every family has a `base`, a `swap` (the two roles exchange values) and an `absent` variant (one member of each pair removed, its look-alike kept).
- **A factorial manifest:** absent member × distractor placement (header, body, list/table, closing) × wording (explicit, implicit) × duplicate value. With 32 families, every combination appears exactly once per pair. A system that keys on position or label words shows up in the per-cell false-match counts.
- **Seven descriptions per field** (`d0`–`d6`) from different sources:
  - d0: label;
  - d1: definition;
  - d2: Codex;
  - d3: Qwen;
  - d4: Claude in candidate voice;
  - d5: Gemini;
  - d6: GPT.

  The headline metric is recall on the **worst** description.
- **Grounding:** in duplicate cells the value occurs twice and only one occurrence carries the role, so exact-offset scoring separates "right value, wrong place" from correct.

## Data

| Split | Generator | Families × variants | Words per letter | Use |
|---|---|---|---|---|
| `calibration` | G1, hand-written templates | 32 × 3 = 96 | 120–1,000+ | choose thresholds |
| `train` | G1 | 320 × 3 = 960 | same | optional training |
| `test` | G2, Qwen3.5-4B-written templates, reviewed by hand; name pools disjoint from G1 | 32 × 3 = 96 | 120–1,449 | report once, thresholds frozen |

- **Record format** (`spec/GUIDE.md`): `doc_id`, `family_id`, `variant`, `text`, and `fields`. Each field is a `{status: present|absent, values: [{start, end, text}], evidence}` object.
- **Manifests** (`data/*_manifest.json`) record each family's cell per pair.
- **Field definitions and the seven descriptions:** `spec/fields.json`.

**Known limits:**
- All letters are synthetic.
- One author wrote G1 and reviewed G2, so this is a diagnostic, not evidence of transfer to real letters.
- Train and calibration share the G1 generator.
- Keyword rules written by the template author score optimistically.

## Scoring

```bash
python tools/score.py test predictions.jsonl            # 1,000-draw family bootstrap CIs
```

`predictions.jsonl` holds one line per answered query:

```json
{"doc_id": "OLT-001-base", "slot": "d1", "field": "employer", "start": 0, "end": 31, "text": "Meridian Energy Private Limited"}
```

Leave a query out, or set `start` to null, for "no match".

**Metrics:**
- exact-span recall, precision and F1;
- absent false-match rate;
- worst-description recall;
- both roles right across swap (base and swap, both members);
- absent false matches by manifest cell;
- grounding on duplicate cells (strict vs value-correct);
- family-bootstrap 95% CIs.

**Protocol:**
1. Choose any threshold on `calibration`.
2. Freeze it.
3. Score `test` once.

## Regenerate

```bash
./regenerate.sh      # rebuilds calibration, train, test byte-for-byte and validates them
```

Standard library only (Python 3.9+) for generation, validation and scoring.

## Layout

```text
spec/      fields.json (fields, pairs, descriptions d0–d6), GUIDE.md (annotation rules)
tools/     gen_letters.py, make_manifest.py, validate.py, score.py
pools/     g1.json, g2.json (template pools), train_descriptions.json (disjoint from d0–d6)
data/      splits and manifests
```

## Reference results (measured locally, test split, thresholds frozen on calibration)

| System | Recall | Worst description | Absent FP | F1 |
|---|---|---|---|---|
| GLiNER2.5-base | 0.867 | 0.846 | 0.661 | 0.842 |
| GLiFormer 0.4B v1.5 | 0.771 | 0.689 | 0.502 | 0.795 |
| CalOn 0.6B | 0.705 | 0.615 | 0.465 | 0.722 |
| GLiNER2.5-Decide on GLiNER top-3 | 0.796 | 0.751 | 0.816 | 0.763 |
| typed proposer + fine-tuned 142M cross-encoder | 0.862 | 0.781 | 0.080 | 0.905 |
| qwen3.5:9b, local, whole-letter extract | 0.960 | 0.937 | 0.185 | 0.953 |
| gemma4:e4b, local, whole-letter extract | 0.929 | 0.891 | 0.390 | 0.909 |
| ministral-3:8b, local, whole-letter extract | 0.908 | 0.884 | 0.174 | 0.903 |
| qwen3.5:4b, local, whole-letter extract | 0.907 | 0.880 | 0.340 | 0.896 |
| ministral-3:8b, local, picks among the typed candidates | 0.813 | 0.782 | 0.186 | 0.846 |
| Claude Haiku 5.5, hosted reference, picks among the typed candidates | 0.988 | 0.985 | 0.103 | 0.984 |
| Claude Haiku 5.5, hosted reference, whole-letter extract | 0.929 | 0.910 | 0.151 | 0.922 |

- **LLM rows** use the model's answer as returned, with no threshold: Ollama, temperature 0, JSON-schema output; Haiku via OpenRouter.
- **Worst description:** the lowest recall across d0–d6.
- **GLiFormer** (`knowledgator/gliformer-0.4b-v1.5`, added 2026-12-04): run like GLiNER, with "name : description" as the field label, because `gliformer` 0.1.5 does not pass a text field's `$description` to the model.
- **No system meets both targets yet:** worst-description recall ≥ 0.90 and absent false matches ≤ 0.10.

Hardware, revisions, CIs and commands are in the [nlu-regex report](https://github.com/asadani/nlu-regex/blob/master/next_v2/experiment/REPORT.md).

## Licence

- **Code** (`tools/`, `regenerate.sh`): Apache-2.0, see [LICENSE](LICENSE).
- **Data and specification** (`data/`, `pools/`, `spec/`) and this README: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - The letters are synthetic, made from hand-written templates (G1) and templates written by Qwen3.5-4B (G2, Apache-2.0) with a hand review.
  - Every organisation and person in them is fictional.

## Citation

See [CITATION.cff](CITATION.cff). If you use the benchmark, please cite this repository.
