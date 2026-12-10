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

### PR B: Names that leak

9. **B1. Any letter, with letter boundaries.** A gazetteer name token is a run of Unicode letters,
   with at most one hyphen, and no letter before or after it (`TOKEN_RE`). `name_shaped` keeps a
   token when each hyphen part is one upper-case letter and lower-case letters. Thus `García` is
   one token, not `Garc`, and `Kovács` and `Козлов` are tokens. A combining accent (U+0300 to
   U+036F) counts as a letter, so `García` in decomposed (NFD) form is one token too. The text is
   not normalised, because that changes the offsets. A digit or an underscore is a
   boundary, so `Tuki_Aino`, `Kalle_H` and `A1234Laaksonen` still give the names. A word that is not
   name-shaped gives its name-shaped pieces (`name_tokens`): the cuts are at a hyphen
   (`Virtanen-niminen`) and before an upper-case letter that follows a lower-case letter or starts a
   capitalised piece (`AinoLaaksonen`, `KLaaksonen`). `plausible` in the NER layer uses
   `name_shaped` in place of its own pattern. `LOWER_RE` takes every letter, and
   `lower_names` and `_lower_surname` keep only lower-case matches. Two or three adjacent
   capitalised Cyrillic tokens are one person (score 0.75, parts first, first2 and last). The DVV
   lists do not know Cyrillic names, so no lexicon check applies to them. Thus two capitalised
   Cyrillic words that are no name (`Москва Россия`) are masked as a person. This false positive is
   accepted, because a leaked Cyrillic name costs more. A fourth Cyrillic name part is not covered.
10. **B2. A surname at a sentence start, and "Surname, First".** A lone token with a surname lemma
    at a sentence start goes to the pending lane (score 0.5), as a first name there does. The token
    must be no ordinary word, and Voikko must know it as a name or it must have a letter outside
    ASCII. Before, it was never a candidate: `Virtanen soitti.` and `Sukunimi: Kovács` leaked.
    English words at a line start are DVV surnames too (`From`, 360 holders; `Back`, `Sun`,
    `Long`), and Voikko does not know them as names. A nominative surname, a comma, a space and a
    nominative first name are one person (score 0.9, canonical `First Surname`):
    `Koskinen, Antti`. A second nominative first name after one space joins as `first2`
    (`Laaksonen, Sari Kaarina`). The token must be a surname more often than a first name in the
    DVV counts, so a list of first names (`Mikko, Anna ja Pekka`) gives no pair. In a list of
    surnames and first names (`Korhonen, Mikko ja Virtanen, Anna`), a pair can join the wrong two
    names into one person. Every name is still masked, so the list format stays.
11. **B3. Chat handles.** `handles` finds `first.last` in lower case, also after an `@`. The handle
    ends at a space, a colon, a comma, `;!?`, a closing bracket, a quote mark, a period that no
    word character follows, or the end of the text. It is never part of an email address. The first word must be a
    first-name form with at least `MIN_FIRST_COUNT` holders, and the second a surname form with at
    least `MIN_SURNAME_COUNT` holders. The candidate has two parts (score 0.9), so the dot stays in
    the masked text. `config.yaml:` gives no candidate. The handles run also on JSON strings,
    because a chat export in a tool result holds the same handles.
12. **B4. Three-part names.** A nominative first name, a nominative second first name and a surname,
    each pair separated by one space, are one person with the parts first, first2 and last. The
    surname follows the conditions of the pair rule (`surname` in `detect`). The check for an
    ordinary word at a sentence start reads the first token of the name, so
    `Ensi Toivo Satamarahdin` is no person. Before,
    `Mikko Juhani Virtanen` became the two people `Mikko` and `Juhani Virtanen`. Now a later
    `Mikko Virtanen` is the same entity.
13. **B5. Eight corpus lines (c569 to c576).** Gold spans `Elena Martínez`, `Kovács`, a Cyrillic
    full name, `Heikkilä` at a sentence start, `Väisänen, Kalle`, the handle `jarkko.rinne` and
    `Arto Kalevi Hakkarainen`; the decoy `config.yaml`.

### PR C: Codes and streets

14. **C1. An invalid hetu next to a hetu word.** A code with the shape of a hetu and an invalid check
    character or date is a HETU candidate (score 0.9) when a hetu word is in the five tokens before
    or after it. `HETU_CTX` holds the hetu words: `hetu` and its forms, `henkilötunnus` and its
    forms (also with `o` for `ö`) and `sotu`. The word can follow any character that is not a letter
    or a digit in the same token: `"henkilötunnus": "…"`, `[hetu]`, `Lapsi_1_henkilötunnus:`, and
    compact JSON without spaces.
    Before, such a code was never masked. In REDACT, 276 of 279 identity codes with an invalid
    check character leaked. A user who types a real hetu with a typo next to the word `hetu` leaked
    it too. A code without a hetu word is no candidate (`Tilausnumero 150387-9452`). The score is
    above `PENDING_BELOW`, so the code is masked at once and is not pending. The surrogate is a
    valid code in the 900 to 999 range, as for a valid hetu.
15. **C1b. Two hetu decoys become gold spans.** Phase 3 made c130 (`Kirjoitusvirhe: … ei ole
    kelvollinen henkilötunnus.`) and c131 (`Asiakasnumero … näyttää hetulta`) decoys, because a
    code with an invalid check character was never PII. C1 reverses this decision for a code next
    to a hetu word. The sidecar cannot know if such a code is a typo of a real hetu. A masked
    reference code costs less than a leaked hetu (invariant 1). The plan named only c130. c131 also
    has a hetu word (`hetulta`), so C1 masks it, and the HETU precision gate (100 %) fails if the
    line stays a decoy. `tests/pii/validate.py` accepts a gold HETU span with an invalid check
    character only in a line with the tag `hetu-invalid`. Two new decoys without a hetu word (c577,
    c578) keep the corpus at five hetu decoys.
16. **C2. Street suffixes `-raitio`, `-silta` and `-puisto`.** `STREET_SUFFIX` gets the three
    classes with their nine case forms. Thus `Pasilanraitio 11`, `Pitkäsilta 3` and
    `Hämeenpuisto 12 B 4` are addresses. The new rows come after `portti`, so the case index of
    each older form stays. A lower-case street with a new suffix follows the rules of phase 33:
    `koirapuistossa 3 kertaa` is no address.
17. **C3. Five corpus lines (c577 to c581).** The hetu decoys `Tilausnumero 150387-9452` and
    `sarjanumero 230894-972H` (no hetu word); the gold addresses `Pitkäsilta 3`,
    `Pasilanraitio 11 B 4` and `Koivupuistossa 7`; the lower-case decoy `koirapuistossa 3 kertaa`.

### PR D: Edge cases

18. **D1. A particle with an unknown surname.** `_particle_name` takes one or two particles from the list
    `PARTICLES` (`von`, `van`, `der`, `de`, `la`, `af` and others) between a first name and a name-shaped
    token: `Jan van der Berg`, `Maria de la Chapellen`. When the DVV lists have the surname with this
    particle, the lemma is the DVV surname and the score is 0.95, as before. Otherwise the token is its own
    lemma and the score is 0.75, but only after the particles in `UNKNOWN_PARTICLES` (`von`, `van`, `der`,
    `af`, `zu`) and only when the token is no place, no ordinary word and no `STOP` word. The token checks
    alone do not stop `Eerik den Helige`, `Rosa al Forno` and `Marco el Capitán`: Voikko and Omorfi do not
    know `Helige`, `Forno` and `Capitán`. The particle list stops them. Two nominative first names before the particle are the parts `first` and
    `first2`: `Henrik Aleksander von Grönhagen` is one person, `Henrik Aleksander Grönhagen`. The particles
    stay in the text, unmasked. Before, the DVV lists had to know the surname with its particle, and
    `Grönhagen` leaked. An inflected surname without a DVV lemma is its own lemma: the surrogate is then
    in the nominative.
19. **D2. No surrogate that the gazetteer skips.** `pools()` leaves out a name that the gazetteer does not
    detect when it is alone: a place (`place`), an ordinary word (`common_word`), and a first name that
    the gazetteer reads as a brand (Omorfi `ORG`) or as a place with fewer than `COMMON_NAME_COUNT`
    holders (Omorfi `GEO`: `Jonni`, `Kusti`). The reading rule applies to first names only, because it is
    the rule of the gazetteer for a lone first name. Omorfi gives `GEO` to most surnames too
    (`Virtanen`, `Korhonen`): the plan rule for all rows dropped 2,695 of 3,775 pool surnames. Before,
    a one-word surrogate could be such a name. A later text with the old surrogate then gave no
    candidate, and the collision check did not find it. This was the cause of the flaky test
    `test_old_one_word_surrogate_still_collides_after_the_upgrade`. The test now runs over 30 fixed
    vault secrets (`Vault(secret=)`), so each draw is the same in each run. Without D2, 10 of the 30
    secrets fail. A test checks that no pool name is a place or an ordinary word, and that each pool at the
    gender level keeps at least three names. Some narrow pools (one inflection class and harmony) had
    fewer than three names before D2 too. `pick_name` then takes a wider pool.
20. **D3. ALL-CAPS pairs.** `caps_names` reads tokens of two or more upper-case letters on their
    capitalised form (`KORHONEN` gives `Korhonen`). A nominative first name and a surname
    (`ANNA KORHONEN`), a nominative first name, a second one and a surname (`MIKKO JUHANI VIRTANEN`), and a
    nominative surname, a comma and one or two nominative first names (`KORHONEN, ANNA MARIA`) are one
    person, score 0.9. The thresholds and the count rule of the "Surname, First" pair (B2) apply. A lone
    ALL-CAPS token is never a name, and a word in `LOWER_STOP` is never the surname:
    `OSIO C — UUSI OSOITE` and `PER UNIT` give nothing. A first name in `LOWER_STOP` stays a first name,
    so `JAN VIRTANEN`, `KAI VIRTANEN`, `KORHONEN, KAI` and `TOM LEHTO` mask. Each part carries its case
    from the capitalised form, so the vault learns no ALL-CAPS real form. The surrogate is in normal case (`Hakija: Marita Vitikainen`). Before, ALL-CAPS
    names were no tokens and leaked.
21. **D4. Places that Voikko knows.** `place()` is also true for a word that Voikko knows only as a
    place name (`CLASS` `paikannimi` in each analysis) when each of its DVV lemmas has fewer than
    `LONE_SURNAME_MIN` (200) holders: `Pasilan poliisiasemalla` gives no PERSON (Pasila: 108 surname
    holders). The count limit is necessary: Voikko reads 167 DVV surnames only as places, among them
    `Nieminen` (18,669 holders), `Mäkelä` and `Peltola`. The plan rule without the limit made these
    surnames places, and a lone `Niemiselle` leaked. `Kumpula` (1,237 holders) stays a surname. The
    leak risk: a lone surname with fewer than 200 holders that is also a district or a village
    (`Pasila`, `Kontula`, `Puistola`) is not masked at first sight. A rare surname that is missing from
    the DVV lists and that Voikko reads only as a place is not masked at first sight either, because a
    word with no DVV lemma passes the count limit. The vault layer drops a lone known surname that is a
    place (phase 12). It uses `place(word, voikko=False)`, the rule before D4, so a later lone `Kontulan`
    of a known `Mikko Kontula` still masks. A full name (`Mikko Pasilan`) masks at first sight, because
    the pair rule reads the DVV lemma first.
22. **D5. Five corpus lines (c582 to c586).** Gold spans `Henrik Aleksander von Grönhagen`,
    `VIRTANEN, SARI ANNELI` and `MIKKO LAHTINEN`; the decoys `UUSI OSOITE` (an ALL-CAPS heading) and
    `Pasilan` (a district).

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

### PR B

Corpus gate. Before: 568 lines, the PR A numbers. After: 576 lines. The seven new gold spans add 7
to the PERSON counts, and the gazetteer finds all seven.

| Kind | Recall before | Recall after | Precision before | Precision after |
|---|---|---|---|---|
| PERSON | 427/429 0.995 | 434/436 0.995 | 427/431 0.991 | 434/438 0.991 |
| first-sight names | 278/280 0.993 | 285/287 0.993 | | |
| all other kinds | 1.0 | 1.0 | 1.0 | 1.0 |

False positives, decoy hits and misses: the same as after PR A. The decoy `config.yaml` is not hit.

REDACT FI, full set, vault per record, against the PR A numbers:

| Measure | Before | After |
|---|---|---|
| In-scope entity leak | 9.0 % | 6.8 % |
| PERSON entity leak | 6.3 % | 3.3 % |
| First name / surname / full name entity leak | 1.1 / 6.3 / 9.6 % | 0.7 / 2.8 / 4.3 % |
| False-positive share | 12.6 % | 12.7 % |
| PERSON false positives | 518 | 519 |
| Lower-case vault PERSON false positives | 5 | 5 |

REDACT FI, full set, shared vault, against the PR A numbers. This run used the PR B code before the
review fixes (handle boundaries, combining accents, the three-part sentence-start check):

| Measure | Before | After |
|---|---|---|
| In-scope entity leak | 8.2 % | 6.6 % |
| PERSON entity leak | 5.2 % | 3.1 % |
| False-positive share | 14.6 % | 14.8 % |
| Lower-case vault PERSON false positives | 12 | 13 |

In the shared run, 121 name entity leaks of PR A are masked now, and no new name entity leaks.

179 name entity leaks of PR A are masked now, and no name entity leaks that PR A masked. Most
PERSON false positives that changed only changed the detector: a surname at a sentence start that
NER found before is now a gazetteer candidate. The other new false positives are real names that
REDACT does not label, for example a maiden name after `os.` or a Slack handle after `@`. None is a piece of a glued
word.

### PR C

Corpus gate (`tests/pii/harness.py`, 581 lines): every gate passes. HETU recall and precision are
35/35 (33/33 before), ADDRESS 89/89 (86/86 before). PERSON is the same as after PR B.

REDACT FI, full set, against the PR B numbers. The shared run used the PR C code before the review
fix that also reads a hetu word inside a longer token:

| Measure | Per record, before | Per record, after | Shared, before | Shared, after |
|---|---|---|---|---|
| In-scope entity leak | 6.8 % | 3.7 % | 6.6 % | 3.5 % |
| PERSON entity leak | 3.3 % | 3.3 % | 3.1 % | 3.1 % |
| HETU invalid-checksum entity leak | 98.9 % | 15.1 % | 98.9 % | 14.3 % |
| ADDRESS entity leak | 15.3 % | 13.5 % | 15.3 % | 13.5 % |
| False-positive share | 12.7 % | 12.3 % | 14.8 % | 14.4 % |

No name entity leaks that PR B masked. The new HETU false positives are example codes next to
`henkilötunnus` ("jos henkilötunnus olisi vaikkapa …"), which REDACT does not label.

### PR D

Corpus gate (`tests/pii/harness.py`, 586 lines): every gate passes. The three new gold spans add 3 to the
PERSON counts, and the gazetteer finds all three. The two new decoys are not hit.

| Kind | Recall before | Recall after | Precision before | Precision after |
|---|---|---|---|---|
| PERSON | 434/436 0.995 | 437/439 0.995 | 434/438 0.991 | 437/441 0.991 |
| first-sight names | 285/287 0.993 | 288/290 0.993 | | |
| all other kinds | 1.0 | 1.0 | 1.0 | 1.0 |

REDACT FI, full set, against the PR C numbers, with the review fixes (fresh sidecar per mode):

| Measure | Per record, before | Per record, after | Shared, before | Shared, after |
|---|---|---|---|---|
| In-scope entity leak | 3.7 % | 3.6 % | 3.5 % | 3.4 % |
| PERSON entity leak | 3.3 % | 3.2 % | 3.1 % | 2.9 % |
| False-positive share | 12.3 % | 12.2 % | 14.4 % | 14.3 % |
| PERSON false positives | 519 | 512 | 640 | 633 |
| Lower-case vault PERSON false positives | 5 | 5 | 13 | 13 |

Per record, 9 name entity leaks of PR C are masked now, and no new name entity leaks. Seven PERSON
false positives are gone, all by D4: `Pasilan`, `Pasila` and `Don` (a river for Voikko, a first name
with fewer than 200 holders). No new false positive.
In the shared run, 9 name entity leaks of PR C are masked now, and no new name entity leaks. The seven
false positives that are gone are the same words: the vault matched `Pasilan` and `Pasila` there.
The review fixes (D1 particle list, D3 first names in `LOWER_STOP`, the vault place rule) change no leak count and no false positive. Per record, they add three predictions
that overlap a gold entity, so the false-positive share rounds to 12.2 %.
The shared run used a review version with an extra ALL-CAPS check that was then removed (see "Left as
they are"). Per record, the final code gives the same numbers as that version.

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
- **B1 with `\w` boundaries.** The plan bounded a token with `(?<![\w-])` and `(?![\w-])`. Then a
  name next to a digit or an underscore (`Tuki_Aino`, `Kalle_H`) and a glued name
  (`AinoLaaksonen`) were no tokens. The REDACT per-record PERSON leak rose
  from 6.3 % to 8.4 %, with 272 new name leaks. The kept rule uses letter boundaries and cuts a
  glued word into its name-shaped pieces. These pieces were tokens before PR B too.
- **B2 with every surname lemma.** The plan took every DVV surname lemma at a sentence start. Then
  `From` at the start of a mail header line was a person 44 times in REDACT per record, and `Sun`
  became a vault entity that matched the chat word `sun` in lower case. The kept rule needs a name
  for Voikko or a letter outside ASCII.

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
- A foreign surname in ASCII at a sentence start (`Johnson soitti.`) is not masked at first sight,
  because Voikko does not know it as a name (B2).
- A chat handle masks as two capitalised surrogates (`Jaakko.Kirjonen:`), and the unmask gives
  the capitalised real name (`Mikko.Lahtinen`). This is the same as for other lower-case names.
- A surname that the DVV lists have only without its diacritics is not masked at a sentence start.
- A capitalised park name with a number is an address (C2): `Kaivopuistossa 3 tuntia` masks
  `Kaivopuistossa 3`. The other capitalised suffixes behave the same way, because the count check of
  phase 33 reads only lower-case streets.
- An invalid hetu with a hetu word more than five tokens away is not masked (C1). A word that only
  starts with a hetu word (`hetula`) also counts as a hetu word. This masks more, never less.
- `test_old_one_word_surrogate_still_collides_after_the_upgrade` was flaky (phase 34, "Left as
  they are"). The cause was the surrogate draw (`Jonni`, `Kusti` have a GEO reading). PR D2 fixes it.
- A lone surname with fewer than 200 DVV holders, or with no DVV entry, that Voikko knows only as a
  place (`Pasila`, `Kontula`) is not masked at first sight (D4). The full name masks, and a later lone
  mention of a known person with this surname masks.
- An ALL-CAPS heading of a first name and a surname that are also ordinary words (`RAUHA SAARI`) is
  masked as a person (D3), because the same rule must mask `ANNA KIVI` and `MATTI MÄKI`. A leaked name
  costs more than a masked heading (invariant 1).
- An ALL-CAPS lone name (`KORHONEN`) and an ALL-CAPS name with an unknown surname are not masked
  (D3), also when the vault knows the person. An ALL-CAPS pair of a known person masks with the
  surrogate of that person.

## Status

PR A done 2026-12-10, commit `859b369`. The pseudo-svc pytest suite passes in the image (174
tests) except `test_old_one_word_surrogate_still_collides_after_the_upgrade`, which is flaky as
before: 6 of 20 runs failed on `main`, 5 and 11 of 20 with PR A. The cause is the surrogate draw,
not PR A: the gazetteer gives the same result for `Hei <name>!` on 400 first names before and after.
The corpus gate passes at the phase-33 thresholds (568 lines). `pnpm lint` passes.

PR B done 2026-12-10, commit `357a7ad`. The pseudo-svc pytest suite passes in the image (178 tests).
The corpus gate passes at the phase-33 thresholds (576 lines). `pnpm lint` passes.

PR C done 2026-12-10. The pseudo-svc pytest suite passes in the image (184 tests). The corpus gate
passes at the phase-33 thresholds (581 lines). `pnpm lint` passes.

PR D done 2026-12-10. The pseudo-svc pytest suite passes in the image (216 tests) three times in a
row, and with the review fixes (218 tests). The flaky test passes for each of its 30 secrets in 30 runs. The corpus gate passes at the
phase-33 thresholds (586 lines). `pnpm lint` passes.
