"""Layer 2: every real form stored in the vault, longest match first, case-sensitive (plus lower-case name variants)."""

import re
from collections import defaultdict
from functools import lru_cache

from . import Candidate, trie_pattern
from .gazetteer import (LOWER_STOP, MIN_FIRST_COUNT, MIN_SURNAME_COUNT, _count, _sentence_start, cap, common_word,
                        lemmas, place, plain_word)

NAMES = ("PERSON", "SELF")
MAX_FORM = 256  # longer stored forms are never matched (bounds the trie)
compiles = 0  # regex compiles of the vault matchers (tests assert how many a request costs)


@lru_cache(maxsize=1)
def _nick_forms() -> frozenset[str]:
    """Lower-case forms of the nicknames in nicknames.tsv (veke, vekelle): names that the DVV lists lack."""
    from ..surrogate import name_rows, nicknames

    return frozenset(f.lower() for f, _, _ in name_rows([("first", n) for ns in nicknames().values() for n in ns]))


def _compile(table):
    return re.compile(r"(?<![\w-])(?:" + trie_pattern(table) + r")(?![\w])") if table else None


@lru_cache(maxsize=8)
def _multi(forms: frozenset):
    global compiles
    compiles += 1
    return _compile(forms)


def matcher(vault, user_id: str, side: str = "real"):
    """(finder, form -> [(entity_id, part, analysis, kind)]) for one side of the vault, cached per version.
    The real side also holds the lower-case variant of every name form (laura, aholan); detect() uses
    the variants only for plain text. Stored name forms are always capitalised, so a lower-case
    name key is always a variant."""
    ver = vault.version.get(user_id, 0)
    cache = vault.__dict__.setdefault("matchers", {})
    hit = cache.get((user_id, side))
    if hit and hit[0] == ver:
        return hit[1], hit[2]
    table = defaultdict(list)
    for form, eid, part, analysis, kind in vault.all_forms(user_id, side):
        if len(form) <= MAX_FORM:
            table[form].append((eid, part, analysis, kind))
            if side == "real" and kind in NAMES and form.lower() != form:
                table[form.lower()].append((eid, part, analysis, kind))
    rx = _Finder(table) if table else None
    cache[(user_id, side)] = (ver, rx, table)
    return rx, table


class _Hit:
    def __init__(self, text: str, start: int, end: int):
        self.text, self.s, self.e = text, start, end

    def group(self, _=0) -> str:
        return self.text

    def start(self) -> int:
        return self.s

    def end(self) -> int:
        return self.e


class _Finder:
    """finditer() over vault forms: a token scan for single-token forms and email forms (no regex compile,
    which dominates when a request brings many new people or addresses), a regex for the other forms,
    compiled once per set of such forms. Overlapping hits keep the leftmost, then the longest."""

    TOKEN = re.compile(r"(?<![\w-])\w[\w-]*")
    MAIL = re.compile(r"[\w.+-]{1,64}@[\w-]+(?:\.[\w-]+)+(?::\w+)?")
    MAIL_AT = re.compile(r"(?<![\w-])(?=(" + MAIL.pattern + "))")

    def __init__(self, table, compile=_multi):
        self.words = {f for f in table if self.TOKEN.fullmatch(f) or self.MAIL.fullmatch(f)}
        multi = frozenset(f for f in table if f not in self.words)
        self.multi = compile(multi) if multi else None
        self.mail = any("@" in f for f in self.words)

    def finditer(self, text: str):
        hits = []
        for m in self.TOKEN.finditer(text):
            tok = m.group(0)
            while tok:
                if tok in self.words:
                    hits.append(_Hit(tok, m.start(), m.start() + len(tok)))
                    break
                tok = tok.rpartition("-")[0]  # "Virtanen-niminen": the form may end at a hyphen
        end = 0
        for m in self.MAIL_AT.finditer(text) if self.mail and "@" in text else ():
            cand, at = m.group(1), m.group(1).index("@")
            if m.start() < end:
                continue
            for j in range(len(cand), at, -1):
                if (j == len(cand) or not (cand[j].isalnum() or cand[j] == "_")) and cand[:j] in self.words:
                    hits.append(_Hit(cand[:j], m.start(), m.start() + j))
                    end = m.start() + j
                    break
        if self.multi:
            hits += [_Hit(m.group(0), m.start(), m.end()) for m in self.multi.finditer(text)]
        out, end = [], 0
        for h in sorted(hits, key=lambda h: (h.s, -h.e)):
            if h.s >= end:
                out.append(h)
                end = h.e
        return out


def scoped(vault, user_id: str, entity_ids, lower: bool = False) -> tuple:
    """Ad-hoc (finder, table) over the real forms of a few entities: finds the later mentions of
    people created in this request without recompiling the whole vault. `lower` adds the lower-case
    variants of name forms, as matcher() does (veikko hakala ... veke)."""
    table = defaultdict(list)
    kinds = {i: vault.entity(user_id, i)["kind"] for i in entity_ids}
    for eid in entity_ids:
        for r in vault.forms_for(eid):
            if r["side"] == "real" and len(r["form"]) <= MAX_FORM:
                row = (eid, r["part"], r["analysis"], kinds[eid])
                table[r["form"]].append(row)
                if lower and kinds[eid] in NAMES and r["form"].lower() != r["form"]:
                    table[r["form"].lower()].append(row)
    return _Finder(table, _multi.__wrapped__), table


def detect(text: str, ctx) -> list[Candidate]:
    rx, table = scoped(ctx.vault, ctx.user_id, ctx.only, ctx.lower) if ctx.only else matcher(ctx.vault, ctx.user_id)
    if not rx:
        return []
    found = []
    for m in rx.finditer(text):
        opts = table[m.group(0)]
        if m.group(0).islower() and opts[0][3] in NAMES and not (ctx.lower and plain_word(text, m.start(), m.end())):
            continue  # a lower-case variant: plain text only, never in a path or identifier
        found.append((m, opts))
    hits = []
    for i, (m, opts) in enumerate(found):
        # an adjacent name part of one of the same people: "tiina kokko" is Tiina Kokko, even when a newer
        # entity also owns "tiina" (else "kokko" stays a lone ordinary word and leaks)
        near = {o[0] for j in (i - 1, i + 1) if 0 <= j < len(found)
                and text[min(m.end(), found[j][0].end()):max(m.start(), found[j][0].start())] == " "
                for o in found[j][1]}
        recent = {}
        if len({o[0] for o in opts}) > 1 and ctx.session_id:
            recent = ctx.vault.last_seen(ctx.session_id, [o[0] for o in opts])
        # a neighbour's person, else the most recent referent in the session, else the newest entity
        opts = sorted(opts, key=lambda o: (o[0] in near, recent.get(o[0], 0), o[0]), reverse=True)
        eid, part, analysis, kind = opts[0]
        hits.append((m, eid, part, analysis, kind))
    pending = {r["entity_id"] for r in ctx.vault.pending_list(ctx.user_id) if r["reason"] == "uncertain"} if hits else set()
    out: list[Candidate] = []
    for m, eid, part, analysis, kind in hits:
        prev = out[-1] if out else None
        # "Matti Virtaselle": adjacent parts of the same person become one candidate
        if prev and prev.entity_id == eid and kind in ("PERSON", "SELF") and text[prev.end:m.start()] == " ":
            prev.parts.append(dict(start=m.start(), end=m.end(), part=part, case=analysis))
            prev.end, prev.surface = m.end(), text[prev.start:m.end()]
            continue
        parts = [dict(start=m.start(), end=m.end(), part=part, case=analysis)]
        out.append(Candidate(m.start(), m.end(), kind, "", "vault", 0.5 if eid in pending else 1.0, m.group(0), parts, eid))
    # a lone surname that is also a place or, at sentence start, an ordinary word: Lahden kautta, Koski kuohui.
    # -nen surnames stay: their common-noun twin (virtanen, a small stream) is rare in running text.
    def ordinary(c) -> bool:
        lemma = ctx.vault.entity(ctx.user_id, c.entity_id)["canonical"].split()[-1]
        return not lemma.endswith("nen") and _sentence_start(text, c.start) and common_word(c.surface)

    caseless = text == text.lower()  # no capitals anywhere: case says nothing about a name

    def lone_lower(c) -> bool:  # "laine", "koski": a lower-case lone part that is an ordinary word or no name ("timestamp")
        w = c.surface
        if not (w.islower() and len(c.parts) == 1) or ctx.vault.entity(ctx.user_id, c.entity_id)["confirmed"]:
            return False
        if common_word(w) or w in LOWER_STOP or c.entity_id in pending:
            return True
        named = any(caseless or _count(l, k) >= (MIN_FIRST_COUNT if k == "first" else MIN_SURNAME_COUNT)
                    for l, k in lemmas(cap(w)))
        return not named and w not in _nick_forms()

    def plural_first(c) -> bool:  # "Annoin avaimet": a plural first-name form that is an ordinary word, at sentence start
        p = c.parts[0]
        return p["part"] == "first" and (p["case"] or "").startswith("PL_") and _sentence_start(text, c.start) \
            and common_word(c.surface)

    return [c for c in out if not (lone_lower(c) or c.kind == "PERSON" and len(c.parts) == 1 and (
        plural_first(c) or c.parts[0]["part"] == "last" and (place(c.surface, voikko=False) or ordinary(c))))]
