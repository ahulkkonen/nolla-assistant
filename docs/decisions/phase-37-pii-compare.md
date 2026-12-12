# Phase 37: 1:1 comparison of PII detectors on REDACT FI

Date: 2026-12-11. Follows phase 36 (`phase-36-redact-fixes.md`). Adds `tests/pii/compare/`. The plan is
`thoughts/shared/plans/2026-12-10-pii-compare-benchmark.md`. How to run the comparison and the rules of the run are
in `tests/pii/README.md`, section "Comparison".

## Goal

Measure `pseudo-svc` against open PII detectors on the same Finnish REDACT records, scored by the same code
(`tests/pii/redact.py`). The run must be reproducible and closed against supply-chain changes: hash-locked packages
at least 7 days old, models pinned by revision and file hash, and no network for a detector.

## Decisions

1. **PyPI only, also for torch.** One index keeps `--exclude-newer` and `--require-hashes` in force for every
   package. On x86_64 the PyPI torch wheel pulls CUDA libraries that stay unused. The larger image is accepted.
2. **Models and decoders come from `models.json`.** `fetch.py` downloads each file at build time from the pinned
   Hugging Face revision or the GitHub tarball and checks its SHA-256. A mismatch stops the build.
3. **`opf` is installed from its pinned tarball** with `pip install --no-deps --no-build-isolation`. Its
   dependencies are in the lock. The files that the plan names (`opf/_api.py`, `opf/_core/*.py`,
   `opf/_model/model.py`, `opf/_model/weights.py`, `opf/_common/checkpoint_download.py`,
   `opf/_common/label_space.py`) were read. They call no `subprocess`, `eval`, `exec` or `pickle` at inference
   (`model.eval()` is the torch mode switch). `checkpoint_download.py` downloads a checkpoint from Hugging Face only
   when no model path is given. `detect.py` always gives the path in `/models`, and the container has no network.
4. **The City of Helsinki text-anonymizer is a fourth detector** (`helsinki`), added on 2026-12-11. It is the open
   tool closest to `pseudo-svc`: MIT, made for Finnish text, self-hosted. The tool publishes no trained model, so
   the image build trains it with the tool's own training code, at its default settings and with
   `--seed 78608831`. The build log has the SHA-256 of each model file. spaCy and NumPy get no seed, so a new build
   can give other hashes and slightly other numbers.
5. **`helsinki` uses spaCy 3.8.18, not the 3.8.0 that the tool pins.** spaCy 3.8.0 is yanked on PyPI and has no
   wheel for Linux on aarch64. `fi_core_news_lg` 3.8.0 accepts 3.8.18. The `helsinki` packages are in a second
   virtual environment with their own hash lock, so the lock of the other models does not change.
6. **Every detector runs at its default settings.** No threshold is tuned. `helsinki` runs with its default
   languages `fi` and `en`.

Other commercial and closed tools are not in the comparison. Private AI, Tonic Textual and Azure AI Language need an
account and a licence or send the text to a vendor. Heimdal (Bineric) has closed weights and a paid API. Its paper
gives about 8 % leak on REDACT Finnish, but on another sample and over all data types, so that number is not
comparable with the table below.

## Results

Full split, 537 FI records, commit `77b0815`, entity leak in percent:

| Detector | In scope | Standard policy | All types | PERSON | HETU invalid | Spans with no gold entity | Seconds |
|---|---|---|---|---|---|---|---|
| `pseudo-svc`, `per-record` | 3.6 | 9.8 | 40.0 | 3.2 | 15.1 | 12.2 | 112 |
| `pseudo-svc`, `shared` | 3.4 | 9.5 | 39.7 | 2.9 | 12.9 | 14.3 | 1,550 |
| `bardsai` | 4.8 | 5.4 | 22.2 | 4.7 | 1.8 | 34.5 | 591 |
| `gliner2` | 7.5 | 7.7 | 25.4 | 8.6 | 18.6 | 20.9 | 641 |
| `helsinki` | 10.5 | 14.4 | 38.9 | 6.2 | 8.2 | 57.2 | 33 |
| `openai` | 34.4 | 33.5 | 44.4 | 39.8 | 35.1 | 35.5 | 4,589 |

What the results show:

- `pseudo-svc` has the lowest leak in scope and on names, and the fewest spans with no gold entity.
- `bardsai` is second in scope. It masks more types, so it leaks less in the standard policy and over all types,
  but a third of its spans match no gold entity.
- `pseudo-svc` leaks more invalid identity codes than `bardsai` and `helsinki`. It masks an invalid code only next
  to a hetu word (phase 36, C1), on purpose, so that an order number with the same shape
  (`Tilausnumero 150387-9452`) stays.
- `helsinki` leaks 97.2 % of the addresses. It finds streets only from its Helsinki street list. 7,996 of its
  PERSON spans match no gold entity.
- `openai` is the weakest on Finnish. Its card says "primarily English".

What the results do not show: REDACT is synthetic text, not real documents. REDACT does not label every PII value,
so some spans with no gold entity are real PII. The seconds come from one Mac with an Apple CPU.

## Deviations from the plan

- The plan named three models. `helsinki` was added after the competitor research.
- The memory limit is 5 GiB, not 7 GiB (commit `ba0a415`): the Docker VM has 8 GB and must keep memory for the
  other containers.
- The plan asks for a second full run to show that the numbers repeat. The repeat ran on the sample split
  (`results/2026-12-12-sample.json`), because a full run takes about 2.5 hours. `gliner2`, `openai` and `bardsai`
  gave the same numbers as the sample run of 2026-12-10, which used an earlier build of the image with the same pins.
  `helsinki` gave the same numbers and the same 1,122 spans as its sample run of 2026-12-11 on the same image.

## Status

Done 2026-12-11. The full run gave 0 failed records and 0 span text mismatches for each model. `pnpm lint` passes.
