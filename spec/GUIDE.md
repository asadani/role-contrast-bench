# Offer-letter annotation guide

**Draft 0.1, 29 November 2026. For review before any blind letter is written.** This guide is milestone A's first deliverable in [PLAN.md](../PLAN.md). It tells authors how to write offer-letter families and annotators how to label them, so that the blind set can tell real role understanding apart from position or wording shortcuts.

Files in this folder:

| File | Purpose |
|---|---|
| [fields.json](fields.json) | Release field set, contrast pairs, descriptions given to models, annotator notes |
| [make_manifest.py](make_manifest.py) | Generates a balanced split manifest (which family gets which contrast cell) |
| [validate.py](validate.py) | Checks records and manifests against this guide |
| [example_family.jsonl](example_family.jsonl), [example_manifest.json](example_manifest.json) | One worked family (base, swap, absent) showing the format. Not part of any split. |
| [convert_pilot.py](convert_pilot.py) → [data/](data/) | Converts the pilot into this format as the `dev` split (`dev_pilot.jsonl`, `dev_manifest.json`) |
| [descriptions/](descriptions/) | Prompt and script that generate `d2`–`d4` with a local model (section 6) |

## 1. What the set must decide

For each field, a system gets a letter and a description written in plain words and must return the right span, cite the clause that establishes the role, or return nothing when the letter doesn't state it. The pilot showed two failure modes this set must expose:

- **Role confusion.** The model returns an organisation that could be the employer instead of the one the clause names.
- **Position shortcuts.** In the pilot, which role was absent was correlated with where the leftover name sat. Here every such factor is balanced by the manifest.

## 2. Units

- **Family**: one base letter plus two variants. All three share an author, an issuer template and a split.
- **Variants**:
  - `base`: every contrast pair present.
  - `swap`: for every contrast pair, the two values exchange roles. The value strings stay the same; the wording that assigns roles changes.
  - `absent`: for every contrast pair, one member (chosen by the manifest) is removed. Its former holder stays in the letter exactly once, in a role-neutral mention at the placement the manifest assigns.
- **Splits**: `dev` (the 30 pilot families), `calibration`, `blind`, `confirmation`. A family, its issuer template and its author's paraphrases never cross splits. `blind` and `confirmation` must be written by people (or be redacted real letters), never generated.

## 3. Field set

Defined in [fields.json](fields.json). Four contrast pairs, chosen so the two values can trade places without breaking chronology or magnitude:

| Type | Contrast pair | Why this pair |
|---|---|---|
| Organisation | `employer` ↔ `recruitment_agency` | Same type, both commonly named in offers |
| Person | `hiring_manager` ↔ `signatory` | Any two names can trade these roles |
| Date | `acceptance_deadline` ↔ `document_deadline` | Both fall before joining, either can come first |
| Amount | `joining_bonus` ↔ `relocation_allowance` | Similar magnitude, either can be larger |

Unpaired fields, labelled for breadth but not swapped: `candidate`, `start_date`, `base_salary`, `annual_ctc`, `work_location`.

The organisation field was first called `recruiter`. It was renamed `recruitment_agency` because two independent models, writing as HR specialists, read "recruiter" as an in-house talent-acquisition person, which is common HR usage. The field means the external agency.

Pairs that don't swap plausibly were rejected: start date ↔ acceptance deadline (the deadline must come first) and base salary ↔ joining bonus (magnitudes differ by an order).

## 4. Writing letters (authors)

### 4.1 Realism

Letters must look like real offers, not the pilot's 45-word stubs.

| Length bucket | Words | Share of families |
|---|---|---|
| `short` | under 150 | 25% |
| `medium` | 150–599 | 45% |
| `long` | 600 or more | 30% |

Long letters should push some inputs past CalOn's 1,024-token limit. Include, across the set: letterheads, reference and date blocks, salutations, compensation tables, benefits and policy paragraphs, signature blocks, CC lines, HR contact lines, and legal entity suffixes ("Pvt. Ltd.", "LLP", "Inc."). Use fictional organisations and people. Never reuse a name across families. Use Indian and international formats for dates and amounts (for example "₹18,00,000", "INR 18 lakh", "1 December 2026", "01/12/2026") and record nothing about format in the labels; the span is what is written.

### 4.2 The manifest cell for each pair

[make_manifest.py](make_manifest.py) gives each family one cell per contrast pair. Follow it exactly:

| Factor | Values | Meaning |
|---|---|---|
| `absent_member` | either member of the pair | which role disappears in the `absent` variant |
| `placement` | `header`, `body`, `list_or_table`, `closing` | where the former holder's single neutral mention sits in the `absent` variant; also where the duplicate sits when `duplicate` is true |
| `wording` | `explicit`, `implicit` | `explicit`: the role is stated with a role word or label ("will employ you", "Joining bonus:"). `implicit`: the role follows from structure or context (first-person offer under a letterhead, an unlabelled table row whose meaning is clear from a heading) |
| `duplicate` | true / false | whether one member's value also appears a second time in a neutral position in `base` and `swap` |

With 32 families, every combination of the four factors appears exactly once per pair. That's why the blind and confirmation sets have **32 families, not 30** (see section 9).

### 4.3 Swap rules

- Exchange the roles of both values in every pair. Keep the value strings identical; positions may move.
- Swap structural cues as well. If a letterhead or "for Northwind Analytics" in the signature implies the employer, change or neutralise it in the swap, or the swap contradicts itself.
- The swapped letter must still be plausible. If it isn't, the pair is wrong for that letter; ask the reviewer rather than forcing it.
- Vary the role-assigning wording across families. Don't always use the same verb ("employs", "introduced") or the same sentence order.

### 4.4 Absent rules

- Remove every statement that assigns the absent role, including tables, signature lines and implicit cues.
- Keep the former holder exactly once, at the assigned placement, with a neutral or different function (a CC line, an HR contact, a holiday date, another allowance). The validator checks the count.
- Don't make absence obvious from layout: no "N/A" rows, no empty labels, no "recruitment agency: none".
- Absent means the letter doesn't say who or what holds the role, even if a reader could guess.

### 4.5 Shortcuts to avoid

- Absence always in the last paragraph, or always the second member of a pair.
- The gold value always the first mention, or always in the body.
- Real company names, or names whose wording signals the role ("HireFast Recruiters" as the agency every time). Some agency names should sound like ordinary companies.
- Copying sentences between families.

## 5. Labelling (annotators)

Label every field in [fields.json](fields.json) for every document. Use `absent` for fields the letter doesn't state.

### 5.1 Status

| Status | Use when |
|---|---|
| `present` | The letter states who or what holds the role |
| `absent` | The letter doesn't state it, even if a plausible entity appears |
| `ambiguous` | Two careful readers could disagree, or the letter contradicts itself (for example two clauses name different employers). Excluded from main scores; reported separately and used for the "review" outcome |

### 5.2 Value spans

Half-open character offsets into the exact text, `text[start:end] == value`.

| Type | Include | Exclude |
|---|---|---|
| Organisation | Full name as written in the role-bearing mention, with legal suffix if present there | Leading "the", trailing punctuation |
| Person | Name as written, with initials | Titles and honorifics ("Mr.", "Dr."), job titles |
| Date | The full date expression as written | "on", "by", weekday names outside the date |
| Amount | Currency symbol or code, number and scale word ("₹18,00,000", "INR 18 lakh") | Period ("per annum"), "up to", explanatory text |
| Location | City or office name as written | Street address unless that is the only form given |

Ranges ("₹1,00,000–₹1,50,000") are labelled as one span covering the whole range; note `range` in the notes field.

### 5.3 Evidence and occurrences

- Evidence is the sentence, table row or signature block that establishes the role. Every present field has at least one evidence span.
- The gold value is the occurrence inside an evidence span. Other occurrences of the same string (CC lines, headers) are not accepted, unless they are also evidence.
- If several clauses each establish the role, list all of them; all their occurrences are accepted.

### 5.4 Aliases and defined terms

If the role is established through an alias ("the Company will employ you"), the value is the defined full name at its defining mention ("Northwind Analytics Pvt. Ltd. (the 'Company')"). Evidence includes both the defining mention and the role-bearing clause. Systems returning the alias string are scored wrong for this release (`aliases_accepted` is false).

### 5.5 Hard cases

- **Staffing agency as employer of record**: the agency is the `employer`. Label `recruitment_agency` only if a separate agency sourced the candidate.
- **Letterhead only**: a letterhead plus a first-person offer ("We are pleased to offer you") establishes the employer, with `implicit` wording. A letterhead with no first-person offer does not.
- **Internal talent-acquisition team or in-house recruiter**: not a `recruitment_agency`. Authors may name such a person in letters; it is a realistic distractor.
- **Signature line "for and on behalf of X"**: the person is the `signatory`; X is evidence for `employer` only if nothing contradicts it.
- **Conditional amounts** ("a joining bonus of ₹1,50,000, subject to completing six months"): present; note `conditional`.
- **Relative deadlines** ("return the signed letter within seven days"): present. The value is the relative expression as written ("within seven days"); note `relative`. Normalising it to a calendar date is a separate step.

## 6. Descriptions given to models

Each field has five descriptions in [fields.json](fields.json):

- `d0`: the terse label ("employer").
- `d1`: the canonical one-sentence definition (drafted here; review it).
- `d2`–`d4`: independent wordings that have not seen the blind letters, `d1` or the annotator notes. The [prompts](descriptions/PROMPT.md) give a model only the document type, the field label and a persona. Sources:
  - `d2`, HR specialist: Codex, through the batch prompt, run outside this repository.
  - `d3`, terse developer: local Qwen 3.5 4B through [descriptions/generate.py](descriptions/generate.py).
  - `d4`, candidate: written by you before reading `d1` or the notes.
  - `d5`, HR specialist: Gemini, same batch prompt. A third model family; excluded where a sentence conflicts with the field definition.

  A Qwen-only trial got about one description in eight wrong, mostly in the candidate persona and on Indian HR terms. Review `descriptions/candidates.json`, delete bad entries, then run `--apply`.

Descriptions are frozen with the split before any blind scoring. Results are reported per description and summarised by the worst description per field, which is what the operating point is chosen on. Annotator notes are never shown to a model.

## 7. Double annotation and adjudication

1. Two annotators independently label a stratified 30% sample of each split (stratified by length bucket and wording), without seeing each other's labels.
2. Report agreement before adjudication: Cohen's kappa on status, exact agreement on the chosen entity per field, and exact span match on agreed-present fields.
3. A third person adjudicates disagreements using this guide. If the guide doesn't decide a case, mark it `ambiguous`, record the case and update the guide before labelling continues.
4. Keep the pre-adjudication labels; they feed the ambiguity report.

## 8. Record format

One JSON object per document in a `.jsonl` file. See [example_family.jsonl](example_family.jsonl).

```json
{
  "doc_id": "OLB-007-swap",
  "family_id": "OLB-007",
  "variant": "swap",
  "text": "…the letter, exactly as written…",
  "fields": {
    "employer": {
      "status": "present",
      "values": [{"text": "TalentBridge Search", "start": 230, "end": 249}],
      "evidence": [{"start": 230, "end": 310}],
      "notes": ""
    },
    "recruitment_agency": {"status": "absent", "values": [], "evidence": []}
  }
}
```

Family-level facts (split, author, issuer template, source kind, length bucket, contrast cells) live in the manifest, not in records.

## 9. Splits and QA

| Split | Families | Source | Purpose |
|---|---|---|---|
| `dev` | 30 | The synthetic pilot, converted to this format ([data/dev_pilot.jsonl](data/dev_pilot.jsonl)); `legacy` families, organisation pair only | Diagnosis and design |
| `calibration` | 32 | Synthetic allowed, but from templates and generators not used in dev | Thresholds and operating points |
| `blind` | 32 | Human-written or redacted real letters | The release decision |
| `confirmation` | 32 | Human-written, held back | Used once, after the first design change informed by `blind` |
| `real_text` | about 20 | Public employment agreements, unedited | Diagnostic only, after `blind`; never used for the release decision |

Commands:

```sh
python3 make_manifest.py --split blind --prefix OLB --seed 1 > blind_manifest.json
python3 validate.py blind_letters.jsonl blind_manifest.json
```

`validate.py` checks:
- offsets slice to the value;
- each family has all three variants;
- swaps exchange both values of every pair;
- the absent member is absent while the other is unchanged;
- the former holder appears exactly once;
- duplicate flags and length buckets match the manifest;
- cell balance per split;
- no family or issuer template crosses splits, and blind and confirmation families aren't synthetic;
- every field has three independent descriptions from three authors before blind scoring.

It does not check plausibility or label correctness; that is what review and double annotation are for.

## 10. Decisions

Decided 2026-11-29:

1. **32 families** per human-written split, so every cell of the factorial appears once.
2. **Calibration may be synthetic**, from templates and generators not used in `dev`. Risk to watch: thresholds tuned on cleaner text may be too permissive on blind letters; compare calibration and blind false-match rates.
3. **`d2` from Codex, `d3` from local Qwen, `d4` from you** (section 6). Qwen alone made too many meaning errors for the HR and candidate personas.
4. **Real-text slice: yes, as a separate diagnostic.** About 20 public employment agreements (for example SEC EDGAR exhibit 10 filings; availability and terms not yet checked), unedited, labelled only for fields that occur, with no swap or absent variants. They test real wording and long inputs, not role contrasts, so they are reported separately and run after `blind`. SEC asks automated clients to identify themselves, so downloading by hand is simplest.
5. **Pilot converted to the new format** as the `dev` split. Every field is labelled. Three are present in the pilot letters: `employer`, `recruitment_agency` (the pilot's "recruiter", always an external search firm), and `acceptance_deadline` ("within seven days", relative). The rest are absent. Families are flagged `legacy`: one template, organisation pair only. Known flaws stay visible as validator warnings: the former holder appears twice in 20 of 30 absent variants, and every missing-recruiter family has a duplicate mention.

Still open:

6. **Swapping all four pairs at once.** Each swap and absent variant changes all four pairs, which gets four contrast pairs from every authored letter. The cost is that variants are less minimal than single-pair edits.
7. **Annotators and adjudicator.** Two annotators and a third person to adjudicate are still unnamed.
