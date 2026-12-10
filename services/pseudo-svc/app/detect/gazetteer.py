"""Layer 3: DVV first-name and surname gazetteers (CC BY 4.0, release 2026-08-04)."""

import csv
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from .. import forms
from . import Candidate
from .codes import locality

DATA = Path(__file__).resolve().parents[2] / "data" / "dvv"
LETTER = r"(?:[^\W\d_]|[\u0300-\u036f])"
TOKEN_RE = re.compile(rf"(?<![^\W\d_])(?<![\u0300-\u036f]){LETTER}+(?:-{LETTER}+)?(?!{LETTER})")
LETTERS_RE = re.compile(rf"{LETTER}+")
SENT_END = re.compile(r"(^|[.!?:;\"”»(\n]\s*|^\s*[-*•]\s*)$")
TITLES = re.compile(
    r"^(hra|rva|nti|herra|rouva|neiti|tohtori|tri|dr|toimitusjohtaja|johtaja|professori|prof|dosentti|"
    r"maisteri|insinööri|lääkäri|opettaja|rehtori|pastori|kirkkoherra|ministeri|presidentti|kollega|"
    r"naapuri|ystävä|kaveri|pomo|esihenkilö|esimies|asiakas|potilas|sihteeri|asianajaja|"
    r"veli|veljeni|sisko|siskoni|sisar|serkku|setä|täti|eno|isä|äiti|mummo|vaari|poika|tytär|vaimo|mies|"
    r"puoliso|kumppani|isoäiti|isoisä|appi|anoppi|vävy|miniä|lanko|käly|tyttöystävä|poikaystävä)$",
    re.I,
)
# capitalised words that start sentences and are also names (Usko, Toivo, Onni): need extra context
MIN_SURNAME_COUNT = 40
MIN_FIRST_COUNT = 50
LONE_SURNAME_MIN = 200  # a lone lower-case surname the lexicon does not know needs this many DVV holders
# A lone lower-case -nen surname that is also an ordinary word (hämäläistä, lahtiseksi) needs this many holders
# and goes to the pending lane (phase-34 decision 1).
FREQUENT_SURNAME_MIN = 5000


@lru_cache(maxsize=1)
def names() -> dict:
    """{'first': {name: (count, gender)}, 'last': {name: count}}"""
    first: dict[str, tuple[int, str]] = {}
    for gender in ("male", "female"):
        with open(DATA / f"first_{gender}.csv", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                n, c = row["name"], int(row["count"])
                if n not in first or first[n][0] < c:
                    first[n] = (c, gender)
    with open(DATA / "surnames.csv", encoding="utf-8") as f:
        last = {row["name"]: int(row["count"]) for row in csv.DictReader(f)}
    return {"first": first, "last": last}


@lru_cache(maxsize=1)
def _index() -> dict[str, list[tuple[str, str]]]:
    idx = defaultdict(list)
    for kind in ("first", "last"):
        for n in names()[kind]:
            idx[n[:2]].append((n, kind))
    return idx


@lru_cache(maxsize=1)
def _voikko():
    import ctypes.util

    if not ctypes.util.find_library("voikko"):
        return None
    try:
        from libvoikko import Voikko  # GPL data, this container only

        return Voikko("fi")
    except Exception:
        return None


def _lcp(a: str, b: str) -> int:
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return i


@lru_cache(maxsize=50000)
def lemmas(word: str) -> tuple[tuple[str, str], ...]:
    """(lemma, 'first'|'last') pairs for a capitalised token, most likely first."""
    db = names()
    out = [(word, k) for k in ("first", "last") if word in db[k]]
    if out:
        return tuple(out)
    v = _voikko()
    if v:
        for a in v.analyze(word):
            base, cls = a.get("BASEFORM", ""), a.get("CLASS", "")
            for k in ("first", "last"):
                if base in db[k] and (cls in ("etunimi", "sukunimi", "paikannimi", "nimi") or not cls):
                    out.append((base, k))
        if out:
            return tuple(dict.fromkeys(out))
    om = forms.omorfi()
    if om:
        for a in om.analyses(word):
            m = re.match(r"\[WORD_ID=([^\]]+)\]", a)
            if m:
                for k in ("first", "last"):
                    if m.group(1) in db[k]:
                        out.append((m.group(1), k))
        if out:
            return tuple(dict.fromkeys(out))
    # suffix fallback: candidates sharing a long prefix, verified by generating their forms
    for n, k in _index().get(word[:2], ()):
        if abs(len(n) - len(word)) <= 7 and _lcp(n, word) >= max(2, len(n) - 3):
            if word in forms.rule_forms(n, k).values():
                out.append((n, k))
    out.sort(key=lambda nk: -(db[nk[1]][nk[0]][0] if nk[1] == "first" else db[nk[1]][nk[0]]))
    return tuple(out)


def _count(lemma: str, kind: str) -> int:
    v = names()[kind].get(lemma)
    return (v[0] if kind == "first" else v) if v else 0


def _sentence_start(text: str, start: int) -> bool:
    return bool(SENT_END.search(text[max(0, start - 4):start])) or start == 0


STOP = frozenset("""The A An My Your Our His Her Its This That These Those Can Could Will Would Please Hi Hello
Dear Thanks Meeting Reminder Deadline Shipping Recipient Summarise Forwarding Notes I We You He She They It Is
Minä Sinä Hän Me Te He Se Ne Tämä Tuo Nämä Missä Mikä Kuka Ja Tai Mutta Kun Jos Että Onko Oliko""".split())
CO_FORMS = frozenset("Oy Oyj Ab Ky Tmi Ry Ltd Inc Gmbh".split())
COMMON_CLASSES = {"nimisana", "laatusana", "nimisana_laatusana", "teonsana", "seikkasana", "asemosana",
                  "suhdesana", "sidesana", "kieltosana", "huudahdussana", "lukusana"}
COMMON_NAME_COUNT = 2000


@lru_cache(maxsize=50000)
def common_word(word: str) -> bool:
    """True when the lower-cased token is an ordinary word (Pojan, Annoin). Needs Voikko or Omorfi."""
    lw = word.lower()
    v = _voikko()
    if v:
        return any(a.get("CLASS") in COMMON_CLASSES for a in v.analyze(lw))
    om = forms.omorfi()
    if om:
        return any("[UPOS=PROPN]" not in a and "BOUNDARY" not in a and "BLACKLIST" not in a
                   for a, _ in om.describe.lookup(lw))
    return False


@lru_cache(maxsize=50000)
def counted(word: str) -> bool | None:
    """Voikko reads the word as a partitive or translative noun, adjective or numeral, the cases a number
    counts (2 kertaa, 3 lasta, 2 tunniksi); None without Voikko."""
    v = _voikko()
    if not v:
        return None
    return any(a.get("SIJAMUOTO") in ("osanto", "tulento") and a.get("CLASS") in COMMON_CLASSES
               for a in v.analyze(word))


@lru_cache(maxsize=50000)
def place(word: str, voikko: bool = True) -> bool:
    """Municipality (any case), a token Voikko knows only as a place name with fewer than LONE_SURNAME_MIN DVV
    holders (Pasilan; Voikko also reads Nieminen and Kumpula only as places), or a token Omorfi knows only as a
    place or a country. voikko=False leaves out the Voikko rule (the vault layer: a known Kontula stays a name)."""
    if locality(word):
        return True
    v = _voikko() if voikko else None
    an = v.analyze(word) if v else []
    if an and all(a.get("CLASS") == "paikannimi" for a in an) \
            and all(_count(lemma, kind) < LONE_SURNAME_MIN for lemma, kind in lemmas(word)):
        return True
    om = forms.omorfi()
    if om:
        props = [a for a, _ in om.describe.lookup(word) if "[UPOS=PROPN]" in a]
        return bool(props) and all("PROPER=GEO" in a or "SEM=COUNTRY" in a or "PROPER=ORG" in a for a in props) \
            or any("SEM=COUNTRY" in a for a in props)
    return False


@lru_cache(maxsize=50000)
def readings(word: str) -> frozenset[str]:
    """Omorfi PROPER tags of a token (FIRST, LAST, GEO, ORG, ...); empty without Omorfi."""
    om = forms.omorfi()
    return frozenset(re.findall(r"\[PROPER=(\w+)\]", "".join(om.analyses(word)))) if om else frozenset()


LOWER_RE = re.compile(r"(?<![\w-])[^\W\d_]{3,}(?:-[^\W\d_]+)?(?![\w-])")
# lower-case chat words that are also DVV names: English words, abbreviations and a conjunction.
# A lower-case first name equal to one of these words is not detected, by choice.
LOWER_STOP = frozenset("max min jan may mark will eli dan ron rose hope grace faith tom kim kai mutta from said and can with "
                       "the per post unit lon lang store".split())


def name_shaped(word: str) -> bool:
    """Each hyphen part is an upper-case letter and lower-case letters, combining accents allowed: García,
    Anna-Liisa, Козлов (not SKU, B, iPhone)."""
    return all(re.sub("[\u0300-\u036f]", "", p).isalpha() and p[:1].isupper() and p[1:].islower()
               for p in word.split("-"))


def name_tokens(text: str):
    """Name-shaped tokens of letters (TOKEN_RE). A word that is not name-shaped gives its name-shaped pieces at a
    hyphen or before an upper-case letter that follows a lower-case letter or starts a capitalised piece:
    Virtanen-niminen, AinoLaaksonen, KLaaksonen."""
    for m in TOKEN_RE.finditer(text):
        w, s = m.group(0), m.start()
        if name_shaped(w):
            yield m
            continue
        cuts = [0, *(k for k in range(1, len(w)) if w[k] == "-" or w[k].isupper()
                     and (w[k - 1].islower() or w[k + 1:k + 2].islower())), len(w)]
        for a, b in zip(cuts, cuts[1:]):
            piece = LETTERS_RE.match(text, s + a + (w[a] == "-"), s + b)
            if piece and piece.end() == s + b and name_shaped(piece.group(0)):
                yield piece


def cyrillic(word: str) -> bool:
    return "Ѐ" <= word[:1] <= "ӿ"


def cap(word: str) -> str:
    """maija -> Maija, anna-liisan -> Anna-Liisan."""
    return "-".join(p[:1].upper() + p[1:] for p in word.split("-"))


def plain_word(text: str, start: int, end: int) -> bool:
    """False inside a path, file name, address or identifier: /data/work/aleksi, laura.txt, laura@x."""
    return text[start - 1:start] not in ("/", "\\", "@", ".", "_", "#") and not re.match(r"[/\\@_]|\.\w", text[end:end + 2])


NAME_CLASSES = ("etunimi", "sukunimi", "paikannimi", "nimi")


@lru_cache(maxsize=50000)
def known_name(word: str) -> bool:
    """Voikko (else Omorfi) knows the capitalised token as a name. DVV alone is not enough for a
    lower-case word: from, said and ma are DVV names too."""
    v = _voikko()
    if v:
        return any(a.get("CLASS") in NAME_CLASSES for a in v.analyze(word))
    return bool(readings(word) & {"FIRST", "LAST"})


@lru_cache(maxsize=2)
def _common_surnames(minimum: int = LONE_SURNAME_MIN) -> dict[str, list[str]]:
    """First two letters -> DVV surnames with at least `minimum` holders (all in the precomputed tables)."""
    idx = defaultdict(list)
    for n, c in names()["last"].items():
        if c >= minimum and n.isalpha():
            idx[n[:2]].append(n)
    return idx


@lru_cache(maxsize=50000)
def surname_shaped(word: str, minimum: int = LONE_SURNAME_MIN) -> str | None:
    """The DVV surname with at least `minimum` holders that the capitalised token is an inflected form
    of (Nyströmille -> Nyström), else None. The bare nominative does not count: from and said are DVV surnames.
    Only the form tables are read, not Voikko or Omorfi: this runs on every unknown lower-case word."""
    if len(word) < 4:
        return None
    return next((n for n in _common_surnames(minimum).get(word[:2], ()) if n != word
                 and _lcp(n, word) >= max(2, len(n) - 3) and word in forms.generate_forms(n, "last").values()), None)


def frequent_surname(text: str, m) -> str | None:
    """The -nen surname with at least FREQUENT_SURNAME_MIN holders that the lone lower-case ordinary word m is an
    inflected form of (hämäläistä -> Hämäläinen), when the word before it is no first name in any case (phase-33
    decision 2 and the pair rule have Mika hämäläistä; Liisan hämäläistä is no lone word either). Adjectives that
    are no such surname (punaista, iloiseksi, suomalaista with 3,114 holders) give None. Only -nen: koski, mäki,
    laine and saari are far more often ordinary words."""
    last = surname_shaped(cap(m.group(0)), FREQUENT_SURNAME_MIN)
    if not (last and last.endswith("nen")):
        return None
    prev = text[max(0, m.start() - 40):m.start()].split()[-1:]  # bounded: this runs on every ordinary word
    w = cap(prev[0].strip(".,:;!?()\"'")) if prev else ""
    return None if w and any(k == "first" for _, k in lemmas(w)) else last


def lower_names(text: str) -> list[Candidate]:
    """Lower-case names, as typed on a phone. Every word must be a name the lexicon knows, or no ordinary
    word and an inflected form of a DVV surname with at least LONE_SURNAME_MIN holders (phase-12 decision 15):
    this also keeps the DVV lookups off ordinary words. A first name followed by a surname is a name unless
    both words are ordinary words (toivo laine); it goes to the pending lane if one of them is. A lone word
    must be no ordinary word and no place, and a common first name or a surname; an ordinary word that is a
    frequent -nen surname (frequent_surname) goes to the pending lane. Without Voikko or Omorfi only pairs are
    found: nothing tells an ordinary word."""
    lexicon = _voikko() is not None or forms.omorfi() is not None
    info = []
    for m in LOWER_RE.finditer(text):
        w = m.group(0)
        if not w.islower() or w in LOWER_STOP or not plain_word(text, m.start(), m.end()):
            continue
        known = not lexicon or known_name(cap(w))
        shaped = None if known or common_word(w) else surname_shaped(cap(w))
        frequent = frequent_surname(text, m) if lexicon and common_word(w) else None
        if not (known or shaped or frequent):
            continue
        lem = lemmas(cap(w)) if known else ((shaped, "last"),) if shaped else ()
        first = next((l for l, k in lem if k == "first" and _count(l, "first") >= MIN_FIRST_COUNT), None)
        last = next((l for l, k in lem if k == "last" and _count(l, "last") >= MIN_SURNAME_COUNT), None)
        if first or last or frequent:
            info.append((m, first, last, common_word(w), frequent))
    out, i = [], 0
    while i < len(info):
        m, first, last, common, frequent = info[i]
        nxt = info[i + 1] if i + 1 < len(info) else None
        if first and nxt and nxt[2] and text[m.end():nxt[0].start()] == " " and not (common and nxt[3]):
            n2 = nxt[0]
            parts = [dict(start=m.start(), end=m.end(), part="first", lemma=first),
                     dict(start=n2.start(), end=n2.end(), part="last", lemma=nxt[2])]
            out.append(Candidate(m.start(), n2.end(), "PERSON", f"{first} {nxt[2]}", "gazetteer",
                                 0.55 if common or nxt[3] else 0.9, text[m.start():n2.end()], parts))
            i += 2
            continue
        i += 1
        if frequent and not place(cap(m.group(0))):
            # hämäläistä, lahtiseksi: masked, and the pending card asks (phase-34 decision 1)
            out.append(Candidate(m.start(), m.end(), "PERSON", frequent, "gazetteer", 0.5, m.group(0),
                                 [dict(start=m.start(), end=m.end(), part="last", lemma=frequent)]))
            continue
        if common or not lexicon or place(cap(m.group(0))):
            continue
        if first and _count(first, "first") >= COMMON_NAME_COUNT and "ORG" not in readings(cap(m.group(0))):
            part, lemma, score = "first", first, 0.7
        elif last and not place(last):
            part, lemma, score = "last", last, 0.8 if last.endswith("nen") else 0.65
        else:
            continue
        out.append(Candidate(m.start(), m.end(), "PERSON", lemma, "gazetteer", score, m.group(0),
                             [dict(start=m.start(), end=m.end(), part=part, lemma=lemma)]))
    return out


PARTICLES = frozenset("von van der den de del della di da dos du la le af zu ter ten el al".split())
UNKNOWN_PARTICLES = frozenset("von van der af zu".split())


@lru_cache(maxsize=1)
def _particles() -> dict[str, list[str]]:
    """Lower-case particles -> the rest of each DVV surname that starts with them: von -> [Hertzen, ...],
    de la -> [Chapelle]."""
    out: dict[str, list[str]] = defaultdict(list)
    for n in names()["last"]:
        m = re.fullmatch(r"((?:[a-z]+ )+)(\S.*)", n)
        if m:
            out[m.group(1)[:-1]].append(m.group(2))
    return out


@lru_cache(maxsize=1)
def _nick_formal() -> dict[str, str]:
    """Nickname -> the first formal name that nicknames.tsv lists it for: Veke -> Veikko."""
    from ..surrogate import nicknames

    return {n: name for name, nicks in reversed(nicknames().items()) for n in nicks}


def _particle_name(text: str, m) -> tuple[int, int, str, float] | None:
    """'Carl von Hertzenin' after the first name m: (start, end, lemma, score) of the inflected surname after one or
    two particles (Hertzenin -> Hertzen, 0.95); the particles stay in the text, unmasked. A surname that the DVV
    lists do not have with this particle (von Grönhagen, van der Berg) is its own lemma, score 0.75, only after
    UNKNOWN_PARTICLES and when it is no place, ordinary word or STOP word (Eerik den Helige, Rosa al Forno)."""
    pm = re.match(r" ((?:[a-z]{2,5} ){1,2})", text[m.end():m.end() + 13])
    particle = pm.group(1)[:-1] if pm else ""
    if not particle or not all(p in PARTICLES for p in particle.split()):
        return None
    tm = TOKEN_RE.match(text, m.end() + pm.end())
    if not tm or not name_shaped(tm.group(0)):
        return None
    tail = tm.group(0)
    lemma = next((n for n in _particles().get(particle, ()) if tail in forms.rule_forms(n, "last").values()), None)
    if lemma:
        return tm.start(), tm.end(), lemma, 0.95
    if set(particle.split()) <= UNKNOWN_PARTICLES and tail not in STOP and not (place(tail) or common_word(tail)):
        return tm.start(), tm.end(), tail, 0.75
    return None


def _lower_surname(text: str, m) -> tuple[int, int, str, float] | None:
    """'Jari pouta' after the first name m: (start, end, lemma, score) of the lower-case word after one space when
    it is a DVV surname with at least MIN_SURNAME_COUNT holders, or an inflected form of one, and no place (with
    one exception, below). The score is 0.9, or 0.75 when the word is also an ordinary word. Without Voikko or
    Omorfi nothing tells an ordinary word, so every pair scores 0.75: such a pair never upgrades an existing
    entity (decision 19)."""
    lm = LOWER_RE.match(text, m.end() + 1) if text[m.end():m.end() + 1] == " " else None
    if not lm or not lm.group(0).islower() or lm.group(0) in LOWER_STOP or not plain_word(text, lm.start(), lm.end()):
        return None
    w = cap(lm.group(0))
    last = next((l for l, k in lemmas(w) if k == "last" and _count(l, "last") >= MIN_SURNAME_COUNT), None) \
        or surname_shaped(w)
    if not last:
        return None
    lexicon = _voikko() is not None or forms.omorfi() is not None
    # "Anu rannalle", "Mika salmelle": a place reading (ranta, salmi) does not stop an ordinary word that is an
    # inflected form of a surname with LONE_SURNAME_MIN holders, after a first name in the nominative (a Finnish
    # full name inflects only the surname). "Liisan rannalle" and "Riikka kotona" stay (phase-33 decision 2).
    if place(w) and not (lexicon and m.group(0) in names()["first"] and common_word(lm.group(0)) and surname_shaped(w)):
        return None
    if lexicon and common_word(m.group(0)) and common_word(lm.group(0)):
        return None  # Ensi vuoden, Toivo laine: two ordinary words, as in lower_names
    # ponytail: a surname that is also an ordinary word (pouta, laine, koski, mäki) still scores 0.75, above
    # PENDING_BELOW, because a leaked surname costs more than a masked word. Ceiling: "Pekka koski minua" is masked.
    # Upgrade: lower the score when Voikko reads the word as a verb in this position.
    return lm.start(), lm.end(), last, 0.9 if lexicon and not common_word(lm.group(0)) else 0.75


def first_last(word: str) -> tuple[str | None, str | None]:
    """The first-name lemma with at least MIN_FIRST_COUNT holders and the surname lemma with at least
    MIN_SURNAME_COUNT holders of a capitalised token, or None."""
    lem = lemmas(word)
    return (next((l for l, k in lem if k == "first" and _count(l, "first") >= MIN_FIRST_COUNT), None),
            next((l for l, k in lem if k == "last" and _count(l, "last") >= MIN_SURNAME_COUNT), None))


HANDLE_RE = re.compile(r"(?<![\w.@-])@?([a-zåäö]+)\.([a-zåäö]+)(?=[\s:,;!?)\]\"'”]|\.(?!\w)|$)(?!\S*@)")


def handles(text: str) -> list[Candidate]:
    """Chat handles first.last (mikko.lahtinen: ok): a first name and a surname above the thresholds. The dot stays."""
    out = []
    for h in HANDLE_RE.finditer(text):
        if h.group(1) in LOWER_STOP or h.group(2) in LOWER_STOP:
            continue
        first, last = first_last(cap(h.group(1)))[0], first_last(cap(h.group(2)))[1]
        if first and last:
            parts = [dict(start=h.start(1), end=h.end(1), part="first", lemma=first),
                     dict(start=h.start(2), end=h.end(2), part="last", lemma=last)]
            out.append(Candidate(h.start(1), h.end(2), "PERSON", f"{first} {last}", "gazetteer", 0.9,
                                 text[h.start(1):h.end(2)], parts))
    return out


def caps_names(text: str) -> list[Candidate]:
    """ALL-CAPS full names (ANNA KORHONEN, KORHONEN, ANNA MARIA): a nominative first name and a surname above the
    thresholds, read on the capitalised form (score 0.9). A lone ALL-CAPS token is never a name (OSIO, UUSI)."""
    toks = [t for t in TOKEN_RE.finditer(text) if len(t.group(0)) > 1 and t.group(0).isupper()]
    word = [cap(t.group(0).lower()) for t in toks]
    lem = [first_last(w) for w in word]
    first = [f == w for (f, _), w in zip(lem, word)]

    def last(k):
        """A surname above the threshold that is no LOWER_STOP word (PER UNIT)."""
        return lem[k][1] and word[k].lower() not in LOWER_STOP

    def sep(k):
        return text[toks[k].end():toks[k + 1].start()] if k + 1 < len(toks) else None

    out, i = [], 0
    while i + 1 < len(toks):
        if sep(i) == ", " and lem[i][1] == word[i] and first[i + 1] and _count(word[i], "last") > _count(word[i], "first"):
            run = [(i, "last"), (i + 1, "first")] + ([(i + 2, "first2")] if sep(i + 1) == " " and first[i + 2] else [])
        elif first[i] and sep(i) == " " and first[i + 1] and sep(i + 1) == " " and last(i + 2):
            run = [(i, "first"), (i + 1, "first2"), (i + 2, "last")]
        elif first[i] and sep(i) == " " and last(i + 1):
            run = [(i, "first"), (i + 1, "last")]
        else:
            i += 1
            continue
        parts = []
        for k, part in run:
            lemma = lem[k][1] if part == "last" else word[k]
            case = forms.case_of(word[k], lemma, "last" if part == "last" else "first")
            parts.append(dict(start=toks[k].start(), end=toks[k].end(), part=part, lemma=lemma, case=case))
        canonical = " ".join(p["lemma"] for p in sorted(parts, key=lambda p: ("first", "first2", "last").index(p["part"])))
        start, end = parts[0]["start"], parts[-1]["end"]
        out.append(Candidate(start, end, "PERSON", canonical, "gazetteer", 0.9, text[start:end], parts))
        i += len(run)
    return out


def detect(text: str, ctx=None) -> list[Candidate]:
    toks = [m for m in name_tokens(text) if m.group(0) not in STOP]
    info = [(m, *first_last(m.group(0))) for m in toks]
    out: list[Candidate] = handles(text) + caps_names(text)

    def surname(cur, nxt, head=None) -> bool:
        """nxt is the surname after the name token cur (the pair rule below); head is the first token of the name."""
        head = head or cur
        return bool(nxt) and text[cur[0].end():nxt[0].start()] == " " and nxt[0].group(0) not in CO_FORMS \
            and (nxt[2] or not nxt[1] or nxt[0].group(0).endswith("nen")) \
            and not (not nxt[2] and (place(nxt[0].group(0))
                                     or (_sentence_start(text, head[0].start()) and common_word(head[0].group(0)))))

    full_firsts = set()
    i = 0
    singles = []
    while i < len(info):
        m, first, last = info[i]
        w = m.group(0)
        nxt = info[i + 1] if i + 1 < len(info) else None
        nxt2 = info[i + 2] if i + 2 < len(info) else None
        adjacent = nxt and text[m.end():nxt[0].start()] == " "
        if cyrillic(w):
            run = [m]
            while len(run) < 3 and i + len(run) < len(info) and cyrillic(info[i + len(run)][0].group(0)) \
                    and text[run[-1].end():info[i + len(run)][0].start()] == " ":
                run.append(info[i + len(run)][0])
            if len(run) > 1:
                kinds = ["first", "first2"][:len(run) - 1] + ["last"]
                parts = [dict(start=r.start(), end=r.end(), part=k, lemma=r.group(0)) for r, k in zip(run, kinds)]
                out.append(Candidate(m.start(), run[-1].end(), "PERSON", " ".join(r.group(0) for r in run), "gazetteer",
                                     0.75, text[m.start():run[-1].end()], parts))
                i += len(run)
                continue
        two = first and w in names()["first"] and adjacent and nxt[1] == nxt[0].group(0) and _particle_name(text, nxt[0])
        noble = two or (_particle_name(text, m) if first else None)
        if noble:  # Carl von Hertzenin, Henrik Aleksander von Grönhagen: a surname with a particle
            start, end, lemma, score = noble
            parts = [dict(start=m.start(), end=m.end(), part="first", lemma=first)]
            if two:
                parts.append(dict(start=nxt[0].start(), end=nxt[0].end(), part="first2", lemma=nxt[1]))
            parts.append(dict(start=start, end=end, part="last", lemma=lemma))
            out.append(Candidate(m.start(), end, "PERSON", " ".join(p["lemma"] for p in parts), "gazetteer", score,
                                 text[m.start():end], parts))
            full_firsts.add(first)
            while i < len(info) and info[i][0].start() < end:
                i += 1
            continue
        if last and w == last and nxt and text[m.end():nxt[0].start()] == ", " and nxt[1] == nxt[0].group(0) \
                and (not first or _count(last, "last") > _count(first, "first")):
            n2 = nxt2[0] if nxt2 and text[nxt[0].end():nxt2[0].start()] == " " \
                and nxt2[1] == nxt2[0].group(0) else None
            parts = [dict(start=m.start(), end=m.end(), part="last", lemma=last),
                     dict(start=nxt[0].start(), end=nxt[0].end(), part="first", lemma=nxt[1])]
            if n2:
                parts.append(dict(start=n2.start(), end=n2.end(), part="first2", lemma=nxt2[1]))
            end = parts[-1]["end"]
            out.append(Candidate(m.start(), end, "PERSON", " ".join([nxt[1], *([nxt2[1]] if n2 else []), last]),
                                 "gazetteer", 0.9, text[m.start():end], parts))
            full_firsts.add(nxt[1])
            i += 3 if n2 else 2
            continue
        # full name: a nominative first name followed by a surname or a capitalised word that is not a place or Oy
        # An unknown capitalised word counts as the surname only when the first name is no ordinary word at a
        # sentence start: Voikko reads "Milloin" as a form of Milla, so "Milloin Satamarahdin sopimus" is no person.
        # A nickname counts as the first name only before a known surname: Veke Virtanen is Veikko Virtanen.
        given = (first if w in names()["first"] else None) or (_nick_formal().get(w) if nxt and nxt[2] else None)
        if first and w in names()["first"] and adjacent and nxt[1] == nxt[0].group(0) \
                and surname(nxt, nxt2, info[i]):
            n2, n3 = nxt[0], nxt2[0]
            last_lemma = nxt2[2] or (lemmas(n3.group(0))[0][0] if lemmas(n3.group(0)) else n3.group(0))
            parts = [dict(start=m.start(), end=m.end(), part="first", lemma=first),
                     dict(start=n2.start(), end=n2.end(), part="first2", lemma=nxt[1]),
                     dict(start=n3.start(), end=n3.end(), part="last", lemma=last_lemma)]
            out.append(Candidate(m.start(), n3.end(), "PERSON", f"{first} {nxt[1]} {last_lemma}", "gazetteer",
                                 0.95 if nxt2[2] else 0.75, text[m.start():n3.end()], parts))
            full_firsts.add(first)
            i += 3
            continue
        if given and surname(info[i], nxt):
            n2 = nxt[0]
            last_lemma = nxt[2] or (lemmas(n2.group(0))[0][0] if lemmas(n2.group(0)) else n2.group(0))
            score = 0.95 if nxt[2] else 0.75
            parts = [dict(start=m.start(), end=m.end(), part="first", lemma=given),
                     dict(start=n2.start(), end=n2.end(), part="last", lemma=last_lemma)]
            out.append(Candidate(m.start(), n2.end(), "PERSON", f"{given} {last_lemma}", "gazetteer", score,
                                 text[m.start():n2.end()], parts))
            full_firsts.add(given)
            i += 2
            continue
        mixed = _lower_surname(text, m) if first and ctx is not None and ctx.lower else None
        if mixed:  # Jari pouta: a capitalised first name and a lower-case surname (phase-12 decision 19)
            start, end, lemma, score = mixed
            parts = [dict(start=m.start(), end=m.end(), part="first", lemma=first),
                     dict(start=start, end=end, part="last", lemma=lemma)]
            out.append(Candidate(m.start(), end, "PERSON", f"{first} {lemma}", "gazetteer", score, text[m.start():end], parts))
            full_firsts.add(first)
            i += 1
            continue
        singles.append(info[i])
        i += 1
    for m, first, last in singles:
        w = m.group(0)
        prev_word = text[max(0, m.start() - 200):m.start()].split()[-1:]
        titled = bool(prev_word and TITLES.match(prev_word[0].strip(",.:;()")))
        start_pos = _sentence_start(text, m.start())
        lemma = first or last
        if not titled and (place(w) or (lemma and place(lemma))):
            continue
        if first and not titled and first not in full_firsts:
            r = readings(w)  # Kreetalla (Crete), Elisalle (the operator): a lone rare or brand first name
            if "ORG" in r or ("GEO" in r and _count(first, "first") < COMMON_NAME_COUNT):
                continue
        common = common_word(w)
        score, part = 0.0, None
        if first and first in full_firsts and not (common and w != first):
            score, part = 0.85, "first"  # "Marja Saari ... Marjan hinta"
        elif first and (titled or not start_pos):
            score, part = (0.9 if titled else 0.8), "first"
        elif last and titled:
            score, part = 0.9, "last"
        elif last and not start_pos:
            score, part = (0.8 if last.endswith("nen") else 0.65), "last"
        elif first and start_pos and not common:
            score, part = 0.5, "first"  # pending lane
        elif last and start_pos and not common and (known_name(w) or not w.isascii()):
            score, part = 0.5, "last"
        elif titled and not start_pos:
            score, part, lemma = 0.55, "last", w
        if part and common and not titled and score < 0.85:
            if start_pos or _count(lemma, part) < COMMON_NAME_COUNT:
                continue
        if score >= 0.5:
            lemma = lemma if part != "last" or not first or last else w
            out.append(Candidate(m.start(), m.end(), "PERSON", lemma, "gazetteer", score, w,
                                 [dict(start=m.start(), end=m.end(), part=part, lemma=lemma)]))
    return out + lower_names(text) if ctx is not None and ctx.lower else out
