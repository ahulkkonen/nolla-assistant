# Phase 38: First place on REDACT FI

Date: 2026-12-12. Follows phase 37 (`phase-37-pii-compare.md`). Changes `services/pseudo-svc`, the scorer and the
corpus. The plan is `thoughts/shared/plans/2026-12-12-redact-number-one.md`. The direction came from a Fable 5.2
review of the phase-37 misses (`thoughts/shared/research/2026-12-12-redact-number-one.md`).

## Goal

Make `pseudo-svc` first on the scopes of the comparison that matter to the product: in scope, names, addresses,
identity codes and the identifiers of a standard PII policy. Use rules, not a model. Make the `shared` vault mode
fast. "All types" is not a goal: it holds health data, salaries, dates, cities and job titles, and the assistant must
still understand these.

## Decisions

1. **A dev part and a test part (PR 1, `997c174`).** `redact.py --part dev|test` splits the FI records by
   `sha256(target_pattern_id) % 2`: dev 256 records, test 281. REDACT repeats its templates, so a split by record
   would leak a template into both parts. Rules were tuned on dev misses only. The test part was run only for
   numbers. `--save-preds` saves the sidecar predictions, so a run can be scored again.
2. **No model layer.** A union with `bardsai` would add mainly foreign names (about 0.6 points). It would cost torch,
   about five times the latency, more memory than the 1.5 GiB limit, and a wrong name from the model would poison the
   vault (phase 36).
3. **The vault matcher compiles no regex for single-token and email forms (PR 2, `438b4c3`).** `matcher()` returns a
   `_Finder` over the whole vault: a set scan for single-token and email forms, and one cached regex for the other
   forms. Hits are resolved leftmost, then longest, as the old trie regex did. The full `shared` run went from
   1,550 s to 262 s, with the same leak numbers. The change also fixes a latent bug: `scoped()` never matched an
   email form or a `+358` phone form. The email scan is bounded to 64 characters before `@`.
4. **More hetu cues and three address shapes (PR 3, `76b7696`).**
   - Hetu cues: `hlö-tunnus`, `htunnus`, `henkkari`, `henkilönumero`, and the keys `national_id`, `personal_id`,
     `tax_id` and `ssn`. The hetu is the personal tax number in Finland, so `tax_id` is a hetu cue. The two-word
     English forms ("social security", "tax id" with a space) are no cues, because they are common in software text.
   - A hetu-shaped code with a possible date counts when a cue starts within the 150 characters before it.
   - A housing company (`As Oy`, `Asunto Oy`, `Bostads Ab`, `Kiinteistö Oy` and its name) directly before a street
     is its own ADDRESS entity, so the street keeps its own inflection on unmask.
   - A multi-word street (a genitive word, a separate suffix word and a number). The optional first word must be a
     known first name, so a verb such as "Asun" is not taken.
   - A street with no suffix counts only before a postcode, and not when the word is an ordinary Finnish word
     ("Summa 100, 00100 Helsinki"). This costs three dev misses of the form "Bulevardi N", on purpose.
5. **Kind `DOB` (PR 4, `b88a4c2`).** A date is a date of birth when a birth word (`syntynyt`, `syntyi`,
   `syntymäaika`, `syntymäpäivä`, `synt.`, `born`, `birth`, `birthday`, `birthdate`, `date_of_birth`, `dob`) is in the
   five tokens before it or is the token directly after it. A date after today is no DOB, and a date with another date
   between it and the birth word is no DOB. Shapes: `d.m.yyyy`, `d/m/yyyy`, `yyyy-mm-dd`, `d. <month> yyyy`.
   - The surrogate keeps the year and the format, and has a day from 32 to 39. It is never a real date. Two earlier
     designs were rejected: a plausible date in the same year can equal a real date in either direction, which made
     a cover leak and a wrong restore possible.
   - A known birth date is matched from the vault also without a birth word, as for every other kind. Invariant 1
     wins: a real birth date that comes back in a tool result must not reach the model.
   - Not detected: "kesäkuun 4. päivänä 1949", "4th June 1949", "June 4, 1949", "21 Mar 2003", "4. kesäk. 1949",
     "4.6.49", "1949/06/04" and the US month/day order.
6. **Kind `ID` for codes (PR 5, `6c8a6b6`).** IPv4 needs no word. It is skipped after a version or section word,
   before `/` and a digit, and for the first octets 0, 127 and 255. A passport number, a payment card (Luhn) and a
   business ID (mod 11) count only near their word. Each surrogate is from a range that no real value uses: the
   RFC 5737 documentation networks for IPv4 (which are therefore not detected as real), the letters Å, Ä and Ö for a
   passport (ICAO 9303 allows only A to Z), the prefix 99 for a card (ISO/IEC 7812: no country code 9xx is
   assigned), and a business ID body from 93 to 98 with a valid check digit. No range of business IDs is reserved;
   93 to 98 has not been issued and will not be for decades at the present rate.
7. **Social handles are `ID` (PR 6, `0274054`).** `@name`, `u/name` and `name#1234`, each with a letter. An email,
   `@here` and the other mention keywords, npm scopes, CSS and Sass at-rules, JSDoc tags, common decorators and
   annotations, issue references (`ticket#1234`) and paths are skipped. The canonical is the lower-case handle. Each
   surrogate holds `å`, `ä` or `ö`, so it is never a real handle on the major platforms. `@first.last` with DVV names
   stays PERSON.

## Results

Entity leak in percent, lower is better. `pseudo-svc` at `0274054`; the models from their saved predictions of
2026-12-11 (same pins). Full tables: `tests/pii/README.md`, section "Comparison".

Test part, 281 records, never tuned on:

| Detector | In scope | Standard policy | PERSON | ADDRESS | HETU invalid | Spans with no gold entity |
|---|---|---|---|---|---|---|
| `pseudo-svc`, `per-record` | 3.1 | 4.4 | 3.2 | 6.4 | 10.9 | 14.3 |
| `pseudo-svc`, `shared` | 3.1 | 4.2 | 3.1 | 6.4 | 10.9 | 20.3 |
| `bardsai` | 4.1 | 4.9 | 4.0 | 17.3 | 2.3 | 35.9 |
| `gliner2` | 6.7 | 6.7 | 8.0 | 0.9 | 18.3 | 21.4 |

All 537 records, before and after this phase (`per-record`): in scope 3.6 to 2.7, standard policy 9.8 to 3.9,
PERSON 3.2 to 2.8, ADDRESS 13.5 to 6.2, HETU invalid 15.1 to 7.2, spans with no gold entity 12.2 to 13.1. On the dev
part: in scope 3.5 to 2.2, standard policy 8.9 to 3.4, ADDRESS 22.9 to 6.0, HETU invalid 10.6 to 1.0.

What the results show:

- On the test part, `pseudo-svc` is first in scope, on the standard policy, on names and on spans with no gold
  entity.
- It is not first on addresses and on invalid identity codes in the test part. `gliner2` leaks 0.9 % of the test
  addresses, and `bardsai` 2.3 % of the invalid identity codes. On the full set, `pseudo-svc` is first on addresses
  (6.2 against 7.3).
- The invalid identity codes fell to 1.0 % on dev but stayed at 10.9 % on test. The rules fit the dev forms better
  than the test forms. The test misses were not read, so the cause is not known.
- In `shared` mode the spans with no gold entity rose to 18.9 % on the full set. The vault masks a known birth date
  and a known handle in later records, and REDACT reuses such values across records. Most of these are real values
  that REDACT does not label.

## Deviations from the plan

- The test part was read three times in PR 3 and PR 4 (numbers only), because review fixes changed the rules after
  the first read.
- The final runs used `redact.py` on the host against `pseudo-svc:dev`, not `run.sh`. The rebuild of the compare
  image failed for lack of Docker disk. The models were not run again: their pins did not change, and phase 37 showed
  that their numbers repeat.
- The scorer has no per-cause breakdown of misses (Fable item F7). The raw numbers stay the headline.

## Left as they are

- A 4-part version or section number with no version or section word is masked as `ID`.
- A real user named like a skip word (`@test`, `@app`, `@page`) is not masked.
- Handle forms contain `@`, `/` or `#`, so they go to the regex part of the vault matcher; a chat with many new
  handles can cost a recompile per handle.
- The rest of the `shared` time is the table rebuild in `matcher()` per vault version and the `real_taken` query.
- Two tests are rarely flaky: `test_first_name_and_inflected_surname_with_a_place_reading` (about 1 in 80 runs on
  `main` before this phase) and `test_masked_surrogate_keeps_its_surrogate`.

## Status

Done 2026-12-12. Each PR passed the sidecar suite (428 tests at the end), the corpus gate (689 lines, every gate
including the new `DOB` and `ID` gates) and `pnpm lint`; PR 4 and PR 5 also passed `pnpm typecheck` and the web
vitest suite. Every PR had a review pass, and every blocking finding was fixed before the commit. `VaultScreen.tsx`
got two labels (`syntymäaika`, `tunniste`) and no screenshot review, because no fixture has an entity of these kinds.
