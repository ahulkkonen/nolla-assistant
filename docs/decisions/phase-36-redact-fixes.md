# Phase 36: Fixes from the REDACT evaluation

Date: 2026-12-10. Follows phase 35 (`phase-35-security-fixes.md`). Changes `services/pseudo-svc` and
the corpus. The plan is `thoughts/shared/plans/2026-12-10-pii-redact-fixes.md`. Each PR of the plan
adds its decisions to this record.

## Goal

The Finnish part of REDACT (`tests/pii/redact.py`) showed that one wrong entity poisons the vault.
A wrong PERSON entity matches each of its parts alone in all later text, also in lower case. In the
shared vault mode, 944 of 1,473 false positives were vault PERSON hits, and 307 of these were lower
case (`timestamp`, `the`, `per`). PR A stops the poisoning: fewer wrong entities at creation, and
fewer matches of the wrong entities that already exist.

## Decisions

### PR A: Stop the vault poisoning

1. **A1. A lone lower-case vault hit must be a name.** `vault_rec.detect` drops a lone lower-case
   part when it is an ordinary word (the old rule), a word in `LOWER_STOP`, or a word that is no
   name. In a text with no capital letter, case says nothing about a name: there any DVV lemma makes
   the word a name, so `kaikkonen soitti` masks a known person with a rare surname. In a text with
   capital letters, a writer capitalises names: there the lemma must meet the gazetteer thresholds,
   a first-name lemma with at least `MIN_FIRST_COUNT` (50) holders or a surname lemma with at least
   `MIN_SURNAME_COUNT` (40) holders. Thus `make` (Make, 18 holders) in a REDACT ticket is no name.
   An entity that the owner added (`vault.add`, through `POST /vault/seed`) or confirmed on the
   pending card is never dropped: the seed route now sets `confirmed` on each seeded entity, so
   `pirkkis` masks after the owner adds `Pirkkis`. A form of a nickname in `data/nicknames.tsv` stays
   (`_nick_forms`): `veke` is no DVV name, but it is a form of Veikko. A capitalised lone part stays,
   so the rare surname of a known person still masks. A pair of parts (`visa debit`) also stays.
   `LOWER_STOP` gets seven English and chat words that were in the 30 most frequent vault false
   positives of the shared REDACT run and that are DVV names above the thresholds: `the` (The, 51
   first-name holders), `per` (Per, 1,718), `post` (Post, 49 surname holders), `unit` (Uni, 68),
   `lon` (Lo, 64), `lang` (Lang, 305) and `store` (Store, 157). A lower-case name equal to one of
   these words is not detected, as for the older words in the list. The vault layer also drops these
   words as lone lower-case hits in mixed-case text, on purpose.
2. **A1b. A plural first-name form at a sentence start.** `vault_rec.detect` drops a lone first-name
   part whose vault form is a plural case (`PL_*`), when the word is an ordinary word at a sentence
   start. `Annoin avaimet Anna Lindströmille` made Anna an entity, and the same request then matched
   `Annoin` (the instructive plural of Anna, also "I gave"). A singular form stays:
   `Marjan auto` at a sentence start still masks a known Marja.
3. **A2. No glued names at creation.** Each line of an NER span is its own candidate:
   `Liisa\nVirtanen` gives `Liisa` and `Virtanen`. Edge tokens that are a title (`TITLES`), a stop
   word (`STOP`) or an ordinary word without a DVV lemma are removed. The checks read the token
   without the punctuation `.,:!?;` (`Tri.`). A surname that is also an ordinary word stays,
   because it has a DVV lemma (`Anna Kivi`).
   `plausible` then checks the trimmed span, and the candidate uses the trimmed offsets. Thus
   `Antti\nSyntymäaika` and `Huomenta Liisa` give `Antti` and `Liisa`. The gazetteer pair rule needs
   a first name in the nominative (the token is a DVV first name) and a second token that is no
   company form (`CO_FORMS`: Oy, Oyj, Ab, Ky, Tmi, Ry, Ltd, Inc, Gmbh). A Finnish full name inflects
   only the surname, so `Olen Suomen` (Olen reads as a form of Ole) is no pair. A nickname in
   `nicknames.tsv` counts as the first name before a known surname: `Veke Virtaselle` is one
   person, Veikko Virtanen. Before PR A, `Veke` leaked there too.
4. **A2b. The pair rule reads the current token.** The pair loop used `w` from the token loop
   before it, so `w` was the last capitalised token of the text, not the first name. The loop now
   sets `w = m.group(0)`. The sentence-start check of the pair rule ("Milloin Satamarahdin") thus
   reads the first name, as its comment says. `Maksutapa: Visa Debit` is no pair now: Visa is an
   ordinary word at a sentence start.
5. **A3. Pending stays pending.** `vault_rec.detect` reads the open `uncertain` rows of the pending
   lane once per request. A vault hit of such an entity gets the score 0.5 in place of 1.0, so the
   mention is masked and pending again. After a confirm, the row is closed and the next mention
   scores 1.0. A lone lower-case hit of such an entity is dropped (`per kuukausi` after
   `Per policy`). The reason: the first sighting was a guess below `PENDING_BELOW`, and
   `lower_names` still detects the lower-case names that the lexicon knows.
6. **A4. Dates in brackets and day ranges.** The phone guard checks `DATE_RE` on the raw match
   without a leading bracket, and `DATE_RE` takes a day range with a month (`1-15.3.2024`) and a
   month range (`06-12/2023`). Thus `(09/2023` and `06-12/2023` are no phone numbers. A day range
   without a month (`10-20.2023`, `1-31/2024`) is no date.
7. **A5. "Annoin".** The gazetteer branch for a first name of a full name in the same text
   (score 0.85) skips an inflected form that is an ordinary word (`Annoin`). Such a word falls
   through to the ordinary-word check of the singles loop. The nominative stays in the branch,
   also when it is an ordinary word: `Matti` (also "checkmate") in the glued identifier
   `MattiVirtanenE58291Tuki` after `Käsittelijä: Matti Virtanen`.
8. **A6. Six corpus lines (c563 to c568).** Decoys `Halla Oy` (company form), `Olen` (verb),
   `Visa Debit` (card type), `Annoin` (verb) and `09/2023` (a date as a phone decoy); gold spans
   `Anna Lindströmille` and `Liisa` after `Huomenta`.

## Measured numbers

Docker image `pa-local-pseudo-svc` with all layers, the app code mounted.

Corpus gate (`tests/pii/harness.py`). Before: 562 lines, phase-34 numbers. After: 568 lines. The
two new gold spans add 2 to the PERSON counts.

| Kind | Recall before | Recall after | Precision before | Precision after |
|---|---|---|---|---|
| PERSON | 425/427 0.995 | 427/429 0.995 | 425/429 0.991 | 427/431 0.991 |
| first-sight names | 276/278 0.993 | 278/280 0.993 | | |
| all other kinds | 1.0 | 1.0 | 1.0 | 1.0 |

False positives: the same four (`Saaressa`, `Niemen`, `Sinistä`, `aino`). Decoy hits: the same
three. No new decoy is hit.

REDACT FI, full set (537 records), against the PR 1 baseline:

| Measure | Per record, before | Per record, after | Shared, before | Shared, after |
|---|---|---|---|---|
| In-scope entity leak | 9.0 % | 9.0 % | 7.9 % | 8.2 % |
| PERSON entity leak | 6.3 % | 6.3 % | 4.9 % | 5.2 % |
| False-positive share | 13.3 % | 12.6 % | 20.5 % | 14.6 % |
| Vault PERSON false positives | 85 | 50 | 944 | 418 |
| Lower-case vault PERSON false positives | 25 | 5 | 307 | 12 |

The plan target for the shared mode, fewer than 50 lower-case vault false positives, is met. The
first version of A1 (no count threshold, no new `LOWER_STOP` words, no pending drop) gave 138: `the`
(44), `per` (42), `post` (10) and `unit` (8) are DVV names. The remaining 12 hits include `make`
(5), which is a nickname of Markku in `nicknames.tsv`.

The new misses are all full names with a title, `Dr. Leena Peltola` (2 per record, 17 shared).
A2 removes the title from the NER span, and REDACT counts the title as part of the name, so the
letters of `Dr` count as a leak. This raises the shared-mode in-scope leak by 0.3 points. The name
itself is masked. No other entity leaks that the baseline masked.

Two shared runs on a sidecar that had served the per-record run first stopped near the end: one
request took 46 seconds, more than the 30-second client timeout. The shared run on a fresh sidecar
finished in 19 to 27 minutes with no such request. The cause is not known.

## Rejected variants

- **"Detected alone" rule.** A lone vault part would match only when the detectors also found the
  word alone, without the vault. This rule also drops the lower-case and inflected later mentions
  that only the vault knows (`liisalle`, `Virtasella`), which are leaks. A1 keeps them because they
  have a DVV lemma.
- **Strip list as the only rule.** A fixed list of English and log words (`timestamp`, `agent`,
  `type`) to never match. The list never ends, and it does not cover the next data set. A1 uses the
  DVV lexicon and its thresholds first. `LOWER_STOP` holds only the words that are DVV names above
  the thresholds.
- **A5 for every ordinary word.** The plan skipped the branch for every ordinary word. Then
  `Matti` (an ordinary word, "checkmate") after a colon or a quote mark is at a sentence start
  and leaks. REDACT per record showed two such new misses. The kept rule skips only an inflected
  form.
- **`Laine Oy` as the company decoy.** The plan named `Rakennusliike Laine Oy`. The harness uses
  one vault user for all lines, and earlier lines make people with the surnames Laine and Aalto.
  The capitalised vault part then masks, as A1 intends. The corpus line uses `Halla Oy` (Halla:
  338 first-name holders, an ordinary word, no person in the corpus). The unit test keeps
  `Laine Oy`, with no Laine in its vault.

## Left as they are

- Wrong entities in an existing vault stay until the owner removes them on the vault screen. A1
  stops their lone lower-case non-name parts. Their capitalised parts and their pairs still mask.
- `Maksutapa Visa Debit` (no colon) still makes the pair `Visa Debit`: Visa is a nominative DVV
  first name, and Debit is an unknown capitalised word. The lower-case `visa debit` then masks as a
  pair.
- A rare surname (below the thresholds) of a known person, written in lower case inside a text
  with capital letters, is not masked by the vault layer. In all-lower-case text it masks.
- A first name that is also an ordinary word, alone at a sentence start (`Matti soitti.`,
  `Matti\nVirtanen`), is not masked at first sight. The gazetteer and `plausible` skip it before PR A
  too. This is a follow-up, not a change of this phase.
- A lower-case first name equal to a new `LOWER_STOP` word (`per`, `lang`) is not detected in
  lower case, as for the older words in the list. The capitalised form still masks.
- `test_old_one_word_surrogate_still_collides_after_the_upgrade` stays flaky (phase 34, "Left as
  they are"). The cause is the surrogate draw (`Jonni`, `Kusti` have a GEO reading). PR D2 fixes it.

## Status

PR A done 2026-12-10, not committed. The pseudo-svc pytest suite passes in the image (174
tests) except `test_old_one_word_surrogate_still_collides_after_the_upgrade`, which is flaky as
before: 6 of 20 runs failed on `main`, 5 and 11 of 20 with PR A. The cause is the surrogate draw,
not PR A: the gazetteer gives the same result for `Hei <name>!` on 400 first names before and after.
The corpus gate passes at the phase-33 thresholds (568 lines). `pnpm lint` passes.
