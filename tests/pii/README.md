# Finnish PII test corpus

This directory holds the test set for `services/pseudo-svc` (plan §6, "Expected ceiling", and plan §14, gate 3).
All names are synthetic combinations of common Finnish first names and surnames. All codes are generated. Email addresses use reserved `.example` domains for organisations. Webmail addresses keep real providers, because the surrogate rule depends on the provider, so a name-based address can coincide with a real mailbox by chance.

## Files

| File | Purpose |
|---|---|
| `corpus.jsonl` | 689 labelled texts: c001–c312 from phase 3, c313–c516 from phase 12, c517–c550 from the mixed-case fix, c551–c554 from the memory eval false positives, c555–c559 from phase 33 (street and surname decoys), c560–c562 from phase 34 (adjective decoys), c563–c568 from phase 36 PR A (company, ordinary-word and date decoys), c569–c576 from phase 36 PR B (foreign letters, Cyrillic, sentence-start surnames, "Surname, First", chat handles, three-part names), c577–c581 from phase 36 PR C (invalid hetu decoys without a hetu word, street suffixes -raitio, -silta, -puisto), c582–c586 from phase 36 PR D (a particle with an unknown surname, ALL-CAPS names, a district decoy), c587–c609 from phase 38 PR 3 (hetu cue words and look-back, housing-company prefix, multi-word street, street without a suffix, with decoys), c610–c633 from phase 38 PR 4 (a date of birth next to a birth word, with date decoys), c634–c667 from phase 38 PR 5 (IPv4, passport, payment card and business ID, with version, order-number and no-word decoys), c668–c689 from phase 38 PR 6 (social media handles, with mention, package, decorator, issue and path decoys). Do not edit by hand. |
| `generate.py` | Hand-written source of the corpus with inline markup. Edit this file, then run it to rebuild `corpus.jsonl`. |
| `validate.py` | Checks the corpus and prints the counts per kind and per tag. |
| `vault-seed.json` | The 15 people that the harness registers in the vault before a run. |
| `harness.py` | Sends each text to `POST /mask` and computes recall and precision. Writes `last-run.json`. |
| `last-run.json` | The result of the last full run (2026-12-12, all 689 lines). The root `README.md` links to it. |
| `redact.py` | Scores `POST /mask` on the Finnish part of REDACT, a third-party benchmark. See "REDACT" below. |
| `compare/` | Compares `pseudo-svc` with three open PII models on REDACT. See "Comparison" below. |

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

`PERSON`, `HETU`, `IBAN`, `PHONE`, `ADDRESS`, `POSTCODE_CITY`, `PLATE`, `EMAIL`, `DOB`, `ID`, `ORG`.
`DOB` is a date of birth: a past date with a birth word (`syntynyt`, `syntymäaika`, `born`, `DOB`) in the five words
before it and no other date between them, or in the word directly after it, or with `s.` directly before it.
`ID` is an identifier code. An IPv4 address needs no word. It is skipped when its first octet is 0, 127 or 255, when
it is in a documentation range of RFC 5737, when `/` and a digit follow it (a network), when it is part of a longer
dotted number, or after a version or section word in the two words before it (`v`, `ver`, `versio`, `release`,
`build`, `chapter`, `luku`, `kohta`, `osio`, `§`). A passport number (two letters and seven digits), a payment card
number (13 to 19 digits with a valid Luhn check) and a business ID (Y-tunnus, with a valid check digit) need their
word (`passi`, `passport`; a word with `kortti`, `card`, `visa`, `amex`; `y-tunnus`, `business`, `vat`) in the five
words before or after them. No business ID range is reserved; the surrogates use bodies 9300000–9899999, because
93–98 has not been issued and will not be for decades at the present rate.
A social media handle is also `ID`. It needs no word and starts a word. It is `@` and 2 to 30 letters, digits, `_`
or `.` with no `.` at the end; `u/` and 3 to 20 letters, digits, `_` or `-`; or 3 to 20 letters, digits or `_`, then
`#` and four digits. Each name has at least one letter. A `u/` handle after a word and `/` (`src/u/utils.py`) or
before a `/` (`/u/data/file.txt`) is skipped. A `#` handle directly after `/` or `-` (`owner/repo#1234`) or with a
reference word as its name (`ticket`, `issue`, `bug`, `order`, `tilaus`, `case`, `tiketti`, `item`, `invoice`,
`lasku`) is skipped. The `@` handle is skipped when a letter, a digit or `.` comes directly before the `@` (an email
address), or when `@`, `/`, `-` or `(` comes directly after the name (an email address, a package scope, a CSS rule, a
decorator call). It is also skipped when its first dotted part is a word in `HANDLE_SKIP` in `codes.py` (`@here`,
`@channel`, `@everyone`, `@all`, decorators, annotations, CSS and Sass at-rules, JSDoc tags), or when a dotted part
is `setter`, `getter` or `deleter`. Known cost: a real user whose handle is one of these words (`@test`, `@app`,
`@page`) is not masked. A `first.last` handle with a first name and a surname stays `PERSON`, and the `@` before it
stays. The canonical form is lower case, because the platforms ignore case: `@Kettu` and `@kettu` are one entity. The
surrogate keeps the `@`, the `u/`, the `#` and every other character that is not a letter or a digit. It replaces
each letter with a random lower-case letter and each digit with a random digit, and one of its letters is `å`, `ä` or
`ö`. X, Instagram, Reddit, Discord, Slack and GitHub do not allow these letters in a name, so the surrogate is never
a real handle there. It is also never a real handle that the vault holds for the user.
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
| `DOB` | recall of `DOB` spans | 100 % |
| `ID` | recall of `ID` spans | 100 % |
| `precision PERSON` | precision of predicted `PERSON` spans | 99 % |
| `precision <kind>` | precision of each predicted kind `EMAIL`, `ADDRESS`, `POSTCODE_CITY`, `HETU`, `IBAN`, `PHONE`, `DOB`, `ID` | 100 % |

The report also gives recall for `vault_known_names` (`PERSON` spans whose `ref` is in `vault-seed.json`) and `unseen_names` (all other `PERSON` spans), and recall and precision for `PLATE`, without a threshold. Plates without a context word are expected misses (plan §6, layer 1).

## REDACT

REDACT is a synthetic multilingual PII benchmark from a third party (https://github.com/guneeshvats/REDACT-PII-Benchmark).
Its Finnish part has 40 records in the locked split and 537 records in the full set. The texts are tickets, records,
emails and logs, often with English mixed in. `redact.py` downloads the data at run time, checks the SHA-256 against
the pinned commit and keeps it in `--cache` (default `~/.cache/nolla-redact`). Do not commit the data: the REDACT
Dataset Terms apply to it.

```sh
python3 -I tests/pii/redact.py --dry-run                                   # download, check, self-test
python3 -I tests/pii/redact.py --self-test                                 # self-test only; no data
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py           # locked split, 40 records
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full --vault shared
python3 -I tests/pii/redact.py --split full --preds other.jsonl --name other   # no sidecar
PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full --part dev --save-preds dev.jsonl
```

Parts (`--part`):

- `dev` holds the records whose `target_pattern_id` gives an even number:
  `int(sha256(str(target_pattern_id)).hexdigest(), 16) % 2 == 0`. All records of one template are in the same part.
  The full split has 256 FI records in `dev` and 281 in `test`.
- `test` holds the other records. `all` (default) holds both parts.
- Tune a rule only on `dev`. Read misses and spans with no gold entity only from a `dev` report. Run `test` once at
  the end of a change and record only its numbers.

The report writes the part into the field `part`. A preds file belongs to the part that it was made for, because
the rows follow the records of that part in data order.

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

`--save-preds PATH` writes the sidecar spans of a run to a file in this format, with `"failed": false` and
`"mismatches": 0` as in the rows of `compare/detect.py`. The file holds no record text. Score it again with
`--preds PATH` and the same `--split`, `--language` and `--part`.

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
6. `HETU` is split by checksum. Most REDACT identity codes have an invalid checksum. The sidecar masks a valid
   code, and an invalid code only next to a hetu word (phase 36, C1).
7. A predicted span that overlaps no gold entity counts as a false positive. REDACT does not label every PII value
   (for example, company addresses), so read the list before you call a span a false positive.

The report has no thresholds and the script always exits 0 after a run.


## Comparison

`tests/pii/compare/` compares `pseudo-svc` with four open PII detectors on the same REDACT records. `redact.py` scores
all of them with the same code. The run is manual. CI does not run it.

| Detector | Pin | Licence |
|---|---|---|
| `pseudo-svc`, vault modes `per-record` and `shared` | this repository | MIT |
| `gliner2`: `fastino/gliner2-privacy-filter-PII-multi`, all 42 labels of its card, threshold 0.5 | `1cb4166` | Apache-2.0 |
| `openai`: `openai/privacy-filter`, decoded with `opf` (`github.com/openai/privacy-filter` at `f7f00ca`) | `7ffa9a0` | Apache-2.0 |
| `bardsai`: `bardsai/eu-pii-anonimization-multilang-v3`, decoded with its `pii_detector.py` | `091984b` | Apache-2.0 |
| `helsinki`: `github.com/City-of-Helsinki/text-anonymizer`, Presidio 2.2.366 and spaCy 3.8.18, its model trained at build time from `fi_core_news_lg` 3.8.0, with `en_core_web_sm` 3.8.0 | `4281007` | MIT (code), CC BY-SA 4.0 (model, from `fi_core_news_lg`) |

`bardsai` lists Finnish. `helsinki` is made for Finnish text. `gliner2` lists seven other European languages. OpenAI says "primarily English".

`pii_detector.py` of `bardsai` is code. The image runs it to decode the model output. `models.json` pins it by
SHA-256 at the revision above. It was read on 2026-12-10: it imports only `re`, `torch` and `transformers`.

`helsinki` has its own virtual environment, `/opt/helsinki`, in the same image. `run.sh` starts `detect.py` with
`/opt/helsinki/bin/python` for `helsinki` and with `/opt/venv` for the other models. The tool pins spaCy 3.8.0. The
image pins spaCy 3.8.18, because 3.8.0 is yanked on PyPI and has no wheel for Linux on aarch64. `fi_core_news_lg`
3.8.0 accepts spaCy 3.8.18.

The tool publishes no trained model. The image build trains it with `train_custom_spacy_model/main_train.py` of the
tool, at its default settings and with `--seed 78608831`. Then the build copies the two template files into the model
directory, as `main_train.sh` does, and writes the SHA-256 of each model file into the build log. The build does not
run `evaluation.py`. Facts about the trained model:

- `--seed` sets only the Python `random` module. spaCy and NumPy get no seed, so the model hashes can change between
  builds.
- The template `config.cfg` has no `entity_ruler`. Thus the model drops the entity ruler that the training adds. The
  procedure of the tool does the same.
- The model licence is CC BY-SA 4.0, because the model comes from `fi_core_news_lg`. The tool code is MIT.

`detect.py` builds one `TextAnonymizer` with the default languages `fi` and `en`. For each record, it calls the
analyzer steps of `TextAnonymizer.anonymize()` up to and including `filter_analyzer_results`, and keeps the Presidio
entity types. The default grant list and block list of the tool are empty.

The Helsinki code was read on 2026-12-10. At run time, it opens no network connection, starts no subprocess and reads
only files in its own directory. The training writes only into its own directory. Presidio downloads a spaCy model
with `spacy.cli.download` when the model is not an installed package. Thus the build installs `custom_spacy_model`
with pip. `tldextract` can download the public suffix list. `detect.py` gives it no list URLs and no cache, so it
uses the snapshot in the package and writes a line about this to the log.

Files:

| File | Purpose |
|---|---|
| `requirements.in`, `requirements.lock` | The Python packages. The lock has a SHA-256 for every package. |
| `requirements-helsinki.in`, `requirements-helsinki.lock` | The Python packages of `helsinki` in `/opt/helsinki`, locked the same way. |
| `models.json` | Each model file, the `opf` and Helsinki tarballs, the two spaCy model wheels and the `tiktoken` encoding file, with the revision and the SHA-256. |
| `fetch.py` | Downloads the files of `models.json` at build time. A SHA-256 mismatch stops the build. |
| `Dockerfile` | The image `pa-pii-compare:dev`: the locked packages, the models in `/models`, the trained `helsinki` model, `redact.py` and `detect.py`. |
| `detect.py` | Runs one model on the records and writes a `--preds` file with UTF-16 offsets. `--part` selects the same records as `redact.py --part`. |
| `run.sh` | Builds the images, runs all detectors, scores them and writes `results/<date>-<split>[-<part>].json`. |

Rules of the run:

- Each model container runs with `--network none`, `--memory 5g --memory-swap 5g`, a read-only file system and the user ID of the
  person who starts `run.sh`. The models load only from `/models`, and `helsinki` from `/opt/helsinki-src`. The output directory keeps mode 700.
- `pseudo-svc` runs on a new internal Docker network that has no gateway. `run.sh` removes the network at the end.
- The models run one at a time on the CPU, at their default settings.
- `gliner2` reads long texts with `extract_entities_long`, the chunked reader of the `gliner2` package, at its
  default chunk size.
- `opf` can change the text when the tokenizer round trip is not exact. Then `detect.py` writes no spans for the
  record and the results file lists its index in `failed_records`. A failed record has no spans, so each of its
  entities counts as a leak.
- `detect.py` checks the offsets of each span. It compares the text at the mapped offsets with the span text of the
  model. `span_text_mismatches` in the results file gives the number of spans that do not agree. A correct run has 0.
- `detect_seconds` is the wall time of the detection step in whole seconds. For a model, the step is the
  `detect.py` container: container start, model load and all records. For `pseudo-svc`, the step is the `redact.py`
  container that sends the records to the running sidecar. The sidecar start is not in the time.
- `revision` gives the model commit, or for `pseudo-svc` the commit of this repository. `dirty: true` tells that the
  working tree had changes that were not committed.
- A run writes `results/<date>-<split>.json`, or `results/<date>-<split>-<part>.json` with `--part dev` or
  `--part test`. The file gives the part in the field `part`. If the file exists, the run replaces only the rows of the detectors
  that it ran. Thus a run with `--models` keeps the other rows.
- The results file holds only numbers. The full reports with the misses stay in the temporary directory that `run.sh`
  prints, because the REDACT Dataset Terms apply to the text. The directory also holds the `pseudo-svc` spans of each
  vault mode (`pseudo-svc-<mode>.jsonl`), so `redact.py --preds` can score them again.

Results of 2026-12-12, after phase 38 (`results/2026-12-12-full.json`, `-test.json` and `-dev.json`; entity leak in
percent, lower is better). `pseudo-svc` ran at commit `0274054`. The four models have the same pins as on 2026-12-11,
so their saved predictions of that run were scored again for each part.

The test part (281 records). `pseudo-svc` was tuned on the dev part only, and only numbers were read from the test
part:

| Detector | In scope | Standard policy | All types | PERSON | ADDRESS | HETU invalid | Spans with no gold entity |
|---|---|---|---|---|---|---|---|
| `pseudo-svc`, `per-record` | **3.1** | 4.4 | 36.3 | **3.2** | 6.4 | 10.9 | **14.3** |
| `pseudo-svc`, `shared` | **3.1** | **4.2** | 36.0 | **3.1** | 6.4 | 10.9 | 20.3 |
| `bardsai` | 4.1 | 4.9 | **21.5** | 4.0 | 17.3 | **2.3** | 35.9 |
| `gliner2` | 6.7 | 6.7 | 24.0 | 8.0 | **0.9** | 18.3 | 21.4 |
| `helsinki` | 10.3 | 14.5 | 38.8 | 5.6 | 96.8 | 10.3 | 56.2 |
| `openai` | 32.7 | 31.8 | 42.6 | 38.6 | 58.6 | 30.3 | 38.1 |

All 537 records (the dev part is in it, so `pseudo-svc` has seen half of these records):

| Detector | In scope | Standard policy | All types | PERSON | ADDRESS | HETU invalid | Spans with no gold entity | Seconds |
|---|---|---|---|---|---|---|---|---|
| `pseudo-svc`, `per-record` | **2.7** | 3.9 | 36.1 | **2.8** | **6.2** | 7.2 | **13.1** | 123 |
| `pseudo-svc`, `shared` | **2.6** | **3.8** | 35.7 | **2.6** | **6.2** | 7.2 | 18.9 | 301 |
| `bardsai` | 4.8 | 5.4 | **22.2** | 4.7 | 21.2 | **1.8** | 34.5 | 591 |
| `gliner2` | 7.5 | 7.7 | 25.4 | 8.6 | 7.3 | 18.6 | 20.9 | 641 |
| `helsinki` | 10.5 | 14.4 | 38.9 | 6.2 | 97.2 | 8.2 | 57.2 | 33 |
| `openai` | 34.4 | 33.5 | 44.4 | 39.8 | 58.8 | 35.1 | 35.5 | 4,589 |

The results of 2026-12-11, before phase 38, are in `results/2026-12-11-full.json` and in
`docs/decisions/phase-37-pii-compare.md`.

The scopes are the groups of the scoring rules above: "in scope" holds the types that `pseudo-svc` masks, "standard
policy" adds the identifiers of a standard PII policy, and "all types" holds every disclosed REDACT type, also health
data, salaries, dates and job titles. `pseudo-svc` does not mask these types by design, so its "all types" leak is
high. Each model has 0 failed records and 0 span text mismatches.

What the numbers do not show:

- REDACT is synthetic text. No real documents were used.
- `pseudo-svc` was tuned on REDACT (phase 36 on the full set, phase 38 on the dev part). The models ran untuned, at
  their defaults.
- REDACT does not label every PII value. Some "spans with no gold entity" are real PII, so read the list in the full
  report before you call a span a false positive. In `shared` mode, the vault also masks a known birth date or handle
  in later records, and REDACT reuses such values across records.
- The seconds are the wall time on one Mac with an Apple CPU and Docker, one detector at a time. The model times are
  from the run of 2026-12-11.
- `helsinki` masks addresses only from its Helsinki street list. Most REDACT addresses are elsewhere.

Commands:

```sh
python3 -I tests/pii/compare/detect.py --self-test     # offsets and failed records; no model
tests/pii/compare/run.sh                                # locked split, 40 records
tests/pii/compare/run.sh --split full                   # 537 records
tests/pii/compare/run.sh --split full --part dev        # 256 records, the dev part
tests/pii/compare/run.sh --no-build --models openai     # one model, with the images of an earlier run
```

The build needs about 30 GB of free Docker disk, because Docker keeps the build cache next to the image. With the
cache, a second build takes seconds. If a model container fails, `run.sh` writes the exit code into the results file
and continues with the next detector. Exit code 137 means that Docker stopped the container for lack of memory. Stop
other containers, then run that model again with `--models`.

`openai` needs the most memory. On the longest sample record (1,849 tokens, one window of the default 4,096 tokens),
the container used 4.49 GiB at its peak: 3.36 GiB after the model load and up to 4.33 GiB of anonymous memory in the
forward pass. The limit of 5 GiB stops the container before the Docker VM runs out of memory. The Docker VM must
have about 5 GB free when `openai` starts. If another container uses that memory, the VM stops the model container
with exit code 137, also below the 5 GiB limit.

To change a pin:

1. Choose a revision or a version that is at least 7 days old.
2. For a model, change the revision in `models.json`. Download each file of the revision and put its SHA-256 in
   `models.json` (`shasum -a 256 <file>`).
3. For a package, change `requirements.in` and make the lock again with a new cut-off:

   ```sh
   cd tests/pii/compare
   uv pip compile requirements.in --universal --python-version 3.12 \
     --exclude-newer 2026-12-03T00:00:00Z --generate-hashes -o requirements.lock
   ```

   For a `helsinki` package, change `requirements-helsinki.in` and make `requirements-helsinki.lock` with the same
   command.

4. Run `run.sh --split full` and add the new results file. Keep the old results files.
