# Finnish PII test corpus

This directory holds the test set for `services/pseudo-svc` (plan §6, "Expected ceiling", and plan §14, gate 3).
All names are synthetic combinations of common Finnish first names and surnames. All codes are generated. Email addresses use reserved `.example` domains for organisations. Webmail addresses keep real providers, because the surrogate rule depends on the provider, so a name-based address can coincide with a real mailbox by chance.

## Files

| File | Purpose |
|---|---|
| `corpus.jsonl` | 576 labelled texts: c001–c312 from phase 3, c313–c516 from phase 12, c517–c550 from the mixed-case fix, c551–c554 from the memory eval false positives, c555–c559 from phase 33 (street and surname decoys), c560–c562 from phase 34 (adjective decoys), c563–c568 from phase 36 PR A (company, ordinary-word and date decoys), c569–c576 from phase 36 PR B (foreign letters, Cyrillic, sentence-start surnames, "Surname, First", chat handles, three-part names). Do not edit by hand. |
| `generate.py` | Hand-written source of the corpus with inline markup. Edit this file, then run it to rebuild `corpus.jsonl`. |
| `validate.py` | Checks the corpus and prints the counts per kind and per tag. |
| `vault-seed.json` | The 15 people that the harness registers in the vault before a run. |
| `harness.py` | Sends each text to `POST /mask` and computes recall and precision. Writes `last-run.json`. |
| `last-run.json` | The result of the last full run (2026-12-10, all 576 lines). The root `README.md` links to it. |
| `redact.py` | Scores `POST /mask` on the Finnish part of REDACT, a third-party benchmark. See "REDACT" below. |

Commands:

```sh
python3 -I tests/pii/generate.py                       # rebuild corpus.jsonl
python3 -I tests/pii/validate.py                       # check the corpus
python3 -I tests/pii/harness.py --dry-run              # check the corpus, no sidecar
PSEUDO_URL=http://pseudo-svc:8000 python3 -I tests/pii/harness.py
```

## Line format

```json
{ "id": "c001", "text": "...", "tags": ["genitive"],
  "spans":  [{ "start": 10, "end": 25, "kind": "PERSON", "canonical": "Mikko Virtanen", "ref": "Mikko Virtanen", "note": "genetiivi" }],
  "decoys": [{ "start": 30, "end": 41, "kind": "HETU", "note": "väärä tarkistemerkki" }] }
```

- `start` and `end` are UTF-16 code unit offsets into `text`. In JavaScript, `text.slice(start, end)` gives the surface form.
- `canonical` is the base form: nominative singular for names (`Virtaselle` gives `Virtanen`), the compact code for codes (`FI1912389078666617`, `+358405562190`, `210165-976L`), and the nominative street form for addresses (`Mannerheimintie 12`).
- `ref` (PERSON only) is the full name of the person that the mention refers to. The harness uses `ref` to put a mention in the vault-known group or in the unseen group.
- `note` tells the case, the consonant gradation, or the referent of a first name or a nickname.
- `decoys` (optional) are strings that look like PII but are not PII: invalid hetu codes, order numbers, product codes, and place names that are also surnames. Decoys are not gold spans. The harness reports each decoy that a prediction overlaps.
- `tags` name the phenomenon in the line. `validate.py` prints the full list.

## Kinds

`PERSON`, `HETU`, `IBAN`, `PHONE`, `ADDRESS`, `POSTCODE_CITY`, `PLATE`, `EMAIL`, `ORG`.
`ORG` spans are not recall targets. They make false positives on brand names measurable.
A `POSTCODE_CITY` span holds the postcode and the city, but only the postcode is masked: the city stays.

## Scoring

1. The harness registers the people in `vault-seed.json` through `seed_vault()`. The phase-3 contract has no create endpoint. Thus the function tries `POST /vault/seed` first. If the sidecar returns 404 or 405, the function sends one short sentence per person to `POST /mask`. Change only this function when the sidecar adds a seed endpoint. Each run uses a new vault user (`pii-harness-<random>`), because the entities of an earlier run would turn unseen names into vault hits.
2. The harness sends each `text` to `POST /mask` with its own `session_id`. The response spans have offsets in the masked text. The harness maps them back to the original text with `real_form`.
3. A gold span is found when predicted spans cover all of its characters (spaces do not count). The predicted kind does not have to match, because the requirement is that the value is masked. A gold span that predictions only overlap is a miss, marked `partial` in `last-run.json`: a partly masked name leaks the rest. For `POSTCODE_CITY` only the five digits must be covered. A span that the sidecar marks `pending` (score below 0.6, phase-34 decision 1) is masked, so it counts like any other span.
4. A predicted span is a true positive when it overlaps a gold span that is not `ORG`. All other predictions are false positives.
5. Recall is computed per gold kind and per group. Precision is computed per predicted kind and per `detector` value in the response. For each detector, the report also gives the share of gold spans that it found first.

Thresholds (phase-12 gate, `docs/decisions/phase-12-pseudo.md`, raised in `docs/decisions/phase-33-recall.md` to the measured floor, rounded down to a whole percent). A run fails (exit code 1) if one threshold is not met:

| Gate | Spans | Minimum |
|---|---|---|
| `codes` | recall of `HETU`, `IBAN`, `PHONE` | 100 % |
| `PERSON` | recall of all `PERSON` spans | 99 % |
| `EMAIL` | recall of `EMAIL` spans | 100 % |
| `ADDRESS` | recall of `ADDRESS` spans (street name and number) | 100 % |
| `POSTCODE_CITY` | recall of `POSTCODE_CITY` spans (the postcode) | 100 % |
| `precision PERSON` | precision of predicted `PERSON` spans | 99 % |
| `precision <kind>` | precision of each predicted kind `EMAIL`, `ADDRESS`, `POSTCODE_CITY`, `HETU`, `IBAN`, `PHONE` | 100 % |

The report also gives recall for `vault_known_names` (`PERSON` spans whose `ref` is in `vault-seed.json`) and `unseen_names` (all other `PERSON` spans), and recall and precision for `PLATE`, without a threshold. Plates without a context word are expected misses (plan §6, layer 1).

## REDACT

REDACT is a synthetic multilingual PII benchmark from a third party (https://github.com/guneeshvats/REDACT-PII-Benchmark).
Its Finnish part has 40 records in the locked split and 537 records in the full set. The texts are tickets, records,
emails and logs, often with English mixed in. `redact.py` downloads the data at run time, checks the SHA-256 against
the pinned commit and keeps it in `--cache` (default `~/.cache/nolla-redact`). Do not commit the data: the REDACT
Dataset Terms apply to it.

```sh
python3 -I tests/pii/redact.py --dry-run                                   # download, check, self-test
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py           # locked split, 40 records
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full --vault shared
python3 -I tests/pii/redact.py --split full --preds other.jsonl --name other   # no sidecar
```

Vault modes (`--vault`):

- `per-record` (default) gives each record its own vault user. Each record is a first sight, so this mode shows
  the leak for a person that the vault does not know yet.
- `shared` uses one vault user for all records. Entities from earlier records become vault hits in later records.
  A wrong entity also matches in later records, so this mode shows vault false positives.

The report writes the mode into the field `vault`. Do not compare a report from before 2026-12-10 with a newer
report. The older reports used one vault user for all records and counted partial and masked entities in scope.

`--preds PATH` scores a saved predictions file with the same code and makes no HTTP call. The file is JSONL. It has
one object for each record of the language, in data order:
`{"record": <index>, "spans": [{"start", "end", "kind", "detector"}]}`. The offsets are UTF-16 units in the original
text. `--name` sets the detector name in the report (default `pseudo-svc`).

Scoring:

1. Only entities with `disclosed: true` are targets. Gold spans whose offsets do not match their string are skipped
   and counted.
2. An entity leaks when one of its letters or digits is not inside a predicted span. Spaces and punctuation do not
   count. The report gives the entity leak and the character leak per group.
3. "in scope" holds the types that `pseudo-svc` masks: names, `National_Identification_Number`, phones, emails and
   addresses. For an address, the city after the postcode is not a target, as in the corpus rule above.
4. "standard policy" holds the in-scope types and the identifiers that a standard PII policy also masks: dates of
   birth, passport, tax, driving licence and card numbers, static IP addresses, social media identifiers, account
   statements and passwords.
5. An entity with a `disclosure_form` other than `complete` is partial or pre-masked (for example,
   "m***@gmail.com"). It counts only in the group "partial or masked". It is not in any other group and not in the
   list of misses.
6. `HETU` is split by checksum. Most REDACT identity codes have an invalid checksum, and the sidecar masks only
   valid ones.
7. A predicted span that overlaps no gold entity counts as a false positive. REDACT does not label every PII value
   (for example, company addresses), so read the list before you call a span a false positive.

The report has no thresholds and the script always exits 0 after a run.

