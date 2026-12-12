"""Score pseudo-svc `POST /mask` against the Finnish part of the REDACT benchmark (third-party, synthetic).

Usage:
  PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py            # locked split, 40 FI records
  PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --split full   # 537 FI records
  PSEUDO_URL=http://127.0.0.1:18000 python3 -I tests/pii/redact.py --vault shared  # one vault user for all records
  python3 -I tests/pii/redact.py --preds other.jsonl --name other   # score saved predictions; no sidecar
  PSEUDO_URL=... python3 -I tests/pii/redact.py --split full --part dev --save-preds dev.jsonl  # dev part; keep spans
  python3 -I tests/pii/redact.py --dry-run     # download, check, profile, self-test; no sidecar
  python3 -I tests/pii/redact.py --self-test   # self-test only; no data

The data is downloaded at run time into --cache and never enters this repository (REDACT Dataset Terms:
https://github.com/guneeshvats/REDACT-PII-Benchmark/blob/main/DATASET_TERMS.md). Writes the report to --out.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import sys
import urllib.request
import uuid
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMIT = "252232ac29669beeb99cb6474eeb2736761be508"
BASE = f"https://media.githubusercontent.com/media/guneeshvats/REDACT-PII-Benchmark/{COMMIT}/data/"
SPLITS = {
    "sample": ("pii_benchmark_sample1000.json", "754f562ce9c3c5b7b663f1ba6127c38a31d93f5631d38364341cb727936234c6"),
    "full": ("pii_benchmark_full.json", "f8cb68bf5e54791decd9190792766b37e623bdb346b1641c1d1fd146ddec6d1c"),
}
# REDACT types that pseudo-svc is built to mask (plan section 6). All other types are out of scope by design.
SCOPE = {
    "Full_Name": "PERSON", "First_Given_Name": "PERSON", "Last_Family_Name": "PERSON", "Preferred_Name": "PERSON",
    "National_Identification_Number": "HETU",
    "Telephone_Numbers_Personal": "PHONE", "Telephone_Numbers_Work": "PHONE",
    "Personal_Email_Address": "EMAIL", "Work_Email_Address": "EMAIL",
    "Address_Personal": "ADDRESS", "Address_Work": "ADDRESS",
}
STANDARD = set(SCOPE) | {"Date_of_Birth", "Passport_Number", "Tax_Reference_Number", "Static_IP_Address",
                         "Social_Media_Identifiers", "Credit_Card_Numbers", "Account_Statements", "Password",
                         "Driving_License_Number"}
PARTS = ("all", "dev", "test")
HETU_RE = re.compile(r"^(\d{6})[-+A-FU-Y](\d{3})([0-9A-Y])$", re.I)
CITY_AFTER_POSTCODE = re.compile(r"\d{5}(\s+\D+)$")


def _harness():
    # -I does not put the script directory on sys.path, so load harness.py by path.
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("pii_harness", HERE / "harness.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


H = _harness()


def fetch(split: str, cache: Path) -> list[dict]:
    name, sha = SPLITS[split]
    path = cache / name
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        print(f"downloading {name} ...", file=sys.stderr)
        with urllib.request.urlopen(BASE + name, timeout=300) as resp:
            path.write_bytes(resp.read())
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha:
        path.unlink()
        raise SystemExit(f"{name}: sha256 {got} does not match the pinned {sha}; the file was removed")
    return json.loads(path.read_text(encoding="utf-8"))


def part(rec: dict) -> str:
    """Dev or test, by template: records of one `target_pattern_id` stay in the same part."""
    return "dev" if int(hashlib.sha256(str(rec["target_pattern_id"]).encode()).hexdigest(), 16) % 2 == 0 else "test"


def pick(recs: list[dict], language: str, which: str = "all") -> list[dict]:
    """Records of the language in data order, only those of part `which` unless it is "all"."""
    return [r for r in recs if r["axes"]["language"] == language and which in ("all", part(r))]


def hetu_valid(s: str) -> bool:
    m = HETU_RE.match(s.strip())
    return bool(m) and "0123456789ABCDEFHJKLMNPRSTUVWXY"[int(m[1] + m[2]) % 31] == m[3].upper()


def gold_spans(rec: dict) -> tuple[list[dict], int]:
    """Disclosed entities with offsets that match their string, in UTF-16 units. Returns (spans, skipped).

    For an in-scope address the city after the postcode is not a target: the city stays by design (phase 3),
    as in the harness POSTCODE_CITY rule."""
    text, out, skipped = rec["text"], [], 0
    for e in rec["entities"]:
        if not e["disclosed"]:
            continue
        if text[e["start"]:e["end"]] != e["entity_string"]:
            skipped += 1
            continue
        start = H.u16len(text[:e["start"]])
        g = {"start": start, "end": start + H.u16len(e["entity_string"]), "type": e["entity_type"],
             "kind": SCOPE.get(e["entity_type"]), "form": e["disclosure_form"]}
        if g["kind"] == "ADDRESS" and (m := CITY_AFTER_POSTCODE.search(e["entity_string"])):
            g["end"] -= H.u16len(m[1])
        if g["kind"] == "HETU":
            g["hetu_valid"] = hetu_valid(e["entity_string"])
        out.append(g)
    return out, skipped


def visible(text: str, gold: dict, preds: list[dict]) -> tuple[int, int]:
    """(letters and digits of the gold span left unmasked, all letters and digits of the gold span). Spaces and
    punctuation leak nothing: the comma between a masked street and a masked postcode is not a leak."""
    inside = [(p["start"], p["end"]) for p in preds if H.overlaps(p, gold)]
    shown = total = 0
    i = gold["start"]
    for ch in H.surface(text, gold):
        n = H.u16len(ch)
        if ch.isalnum():
            total += 1
            shown += not any(s <= i and i + n <= e for s, e in inside)
        i += n
    return shown, total


def score(recs: list[dict], golds: list[list[dict]], preds: list[list[dict]]) -> dict:
    """Entity leak (share of entities with any character visible) and character leak, per group. `golds` and
    `preds` follow the order of `recs`: REDACT reuses `record_id` within a language."""
    ent, leaked, chars, shown_chars = Counter(), Counter(), Counter(), Counter()
    misses, false_pos = [], []
    for r, gs, ps in zip(recs, golds, preds, strict=True):
        rid, text = r["record_id"], r["text"]
        for g in gs:
            shown, total = visible(text, g, ps)
            complete = g["form"] == "complete"
            groups = [f"type {g['type']}", "all types"] if complete else ["partial or masked"]
            if complete and g["type"] in STANDARD:
                groups.append("standard policy")
            if complete and g["kind"]:
                groups += [g["kind"], "in scope"]
                if g["kind"] == "HETU":
                    groups.append("HETU valid checksum" if g["hetu_valid"] else "HETU invalid checksum")
            for k in groups:
                ent[k] += 1
                leaked[k] += shown > 0
                chars[k] += total
                shown_chars[k] += shown
            if shown and complete and g["kind"]:
                misses.append({"record": rid, "type": g["type"], "surface": H.surface(text, g),
                               "partial": shown < total})
        for p in ps:
            if not any(H.overlaps(p, g) for g in gs):
                false_pos.append({"record": rid, "kind": p["kind"], "detector": p["detector"],
                                  "surface": H.surface(text, p)})
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    order = ["in scope", "standard policy", "all types", "PERSON", "HETU", "HETU valid checksum",
             "HETU invalid checksum", "PHONE", "EMAIL", "ADDRESS", "partial or masked"]
    keys = [k for k in order if k in ent] + sorted(k for k in ent if k not in order)
    n_pred = sum(map(len, preds))
    return {
        "leak": {k: {"entities": ent[k], "entity_leak_pct": pct(leaked[k], ent[k]), "chars": chars[k],
                     "char_leak_pct": pct(shown_chars[k], chars[k])} for k in keys},
        "predicted": n_pred,
        "false_positive_pct": pct(len(false_pos), n_pred),
        "false_positives_by_kind": dict(Counter(f["kind"] for f in false_pos).most_common()),
        "misses": misses, "false_positives": false_pos,
    }


def report(res: dict, meta: dict) -> None:
    vault = f", vault {meta['vault']}" if "vault" in meta else ""
    print(f"REDACT {meta['split']} {meta['language']} part {meta['part']}, {meta['detector']}{vault}: "
          f"{meta['records']} records, "
          f"{meta['skipped_misaligned']} misaligned gold spans skipped")
    print(f"  {'group':38} {'entities':>8} {'ent leak %':>10} {'char leak %':>11}")
    for k, v in res["leak"].items():
        print(f"  {k:38} {v['entities']:8} {v['entity_leak_pct']!s:>10} {v['char_leak_pct']!s:>11}")
    print(f"predicted spans {res['predicted']}, overlapping no gold entity {res['false_positive_pct']} % "
          f"{res['false_positives_by_kind']}")


def mask_all(url: str, recs: list[dict], user_id: str, vault: str, post=H.post) -> list[list[dict]]:
    """Predictions from `POST /mask`. Per-record vault mode gives each record its own vault user, so every
    record is a first sight; shared mode lets entities from earlier records become vault hits."""
    preds = []
    for i, r in enumerate(recs):
        uid = f"{user_id}-{i}" if vault == "per-record" else user_id
        resp = post(url, "/mask", {"user_id": uid, "session_id": f"redact-{i}", "text": r["text"]})
        preds.append(H.to_original(r["text"], resp.get("spans", [])))
    return preds


def load_preds(lines: list[str], n: int) -> list[list[dict]]:
    """Predictions from a JSONL file: one object per record in data order, spans in UTF-16 offsets."""
    try:
        rows = [json.loads(line) for line in lines if line.strip()]
        if [r["record"] for r in rows] != list(range(n)):
            raise SystemExit(f"--preds: expected records 0..{n - 1} in order, got {len(rows)} rows")
        return [[{"start": s["start"], "end": s["end"], "kind": s.get("kind", "?"), "detector": s.get("detector", "?")}
                 for s in r["spans"]] for r in rows]
    except (ValueError, KeyError, TypeError) as e:
        raise SystemExit(f"--preds: bad row: {type(e).__name__} {e}") from None


def self_test() -> None:
    text = "Soita Virtaselle numeroon 040 5562190."
    assert visible("Kuja 7, 00530", {"start": 0, "end": 13}, [{"start": 0, "end": 6}, {"start": 8, "end": 13}]) == (0, 10)
    gold = {"start": 6, "end": 16}
    assert visible(text, gold, [{"start": 6, "end": 16}]) == (0, 10)
    assert visible(text, gold, [{"start": 6, "end": 12}]) == (4, 10)
    assert visible(text, {"start": 26, "end": 37}, []) == (10, 10)
    assert hetu_valid("131052-308T") and not hetu_valid("150385-1234") and not hetu_valid("120578-XXXX")
    rec = {"record_id": 1, "text": "Osoite Koivukuja 7, 00530 Helsinki 😀 Mikko", "entities": [
        {"entity_type": "Address_Personal", "entity_string": "Koivukuja 7, 00530 Helsinki", "start": 7, "end": 34,
         "disclosed": True, "disclosure_form": "complete"},
        {"entity_type": "First_Given_Name", "entity_string": "Mikko", "start": 37, "end": 42, "disclosed": True,
         "disclosure_form": "complete"}]}
    golds, skipped = gold_spans(rec)
    assert skipped == 0 and H.surface(rec["text"], golds[0]) == "Koivukuja 7, 00530"
    assert H.surface(rec["text"], golds[1]) == "Mikko", "code point offsets must become UTF-16 offsets"
    res = score([rec], [golds], [[{**golds[0], "kind": "ADDRESS", "detector": "codes"}]])
    assert res["leak"]["ADDRESS"]["entity_leak_pct"] == 0.0 and res["leak"]["PERSON"]["entity_leak_pct"] == 100.0
    assert res["leak"]["standard policy"]["entities"] == 2 and "partial or masked" not in res["leak"]
    masked = {**rec, "entities": [{**rec["entities"][1], "disclosure_form": "partial"}]}
    res = score([masked], [gold_spans(masked)[0]], [[]])
    assert list(res["leak"]) == ["partial or masked"] and not res["misses"]
    seen = []
    mask_all("u", [rec, rec], "x", "per-record", lambda *a: seen.append(a[2]["user_id"]) or {"spans": []})
    mask_all("u", [rec, rec], "x", "shared", lambda *a: seen.append(a[2]["user_id"]) or {"spans": []})
    assert seen == ["x-0", "x-1", "x", "x"]
    lines = [json.dumps({"record": i, "spans": [{**golds[1], "kind": "PERSON", "detector": "t"}]}) for i in range(2)]
    preds = load_preds(lines, 2)
    assert preds[1] == [{"start": 38, "end": 43, "kind": "PERSON", "detector": "t"}]
    assert score([rec, rec], [golds, golds], preds)["leak"]["PERSON"]["entity_leak_pct"] == 0.0
    try:
        load_preds(lines[1:], 2)
        raise AssertionError("a missing record must fail")
    except SystemExit:
        pass
    assert part({"target_pattern_id": 3}) == "dev" and part({"target_pattern_id": 1}) == "test"
    recs = [{"axes": {"language": lang}, "target_pattern_id": t, "i": i}
            for i, (lang, t) in enumerate([("FI", 1), ("FI", 3), ("EN", 3), ("FI", 2), ("FI", 3)])]
    assert [r["i"] for r in pick(recs, "FI", "dev")] == [1, 4]
    assert [r["i"] for r in pick(recs, "FI", "test")] == [0, 3]
    assert [r["i"] for r in pick(recs, "FI")] == [0, 1, 3, 4]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--split", choices=SPLITS, default="sample", help="sample: the locked 1000-record split")
    ap.add_argument("--language", default="FI")
    ap.add_argument("--part", choices=PARTS, default="all",
                    help="dev or test: the half of the records by target_pattern_id (see part()); default all")
    ap.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "nolla-redact")
    ap.add_argument("--out", type=Path, help="report JSON (default: <cache>/run-<split>-<language>[-<part>]-<name>[-<vault>].json)")
    ap.add_argument("--url", default=os.environ.get("PSEUDO_URL"))
    # A fresh vault user per run, so entities from an earlier run do not turn into vault hits. Per-record mode
    # appends the record index to it.
    ap.add_argument("--user-id", default=f"redact-{uuid.uuid4().hex[:8]}")
    ap.add_argument("--vault", choices=["per-record", "shared"],
                    help="per-record (default): a vault user per record (first sight); shared: one vault user for all records")
    ap.add_argument("--preds", type=Path, help="score this predictions JSONL file; no HTTP")
    ap.add_argument("--save-preds", type=Path, help="write the sidecar spans to this JSONL file for --preds")
    ap.add_argument("--name", default="pseudo-svc", help="detector name in the report")
    ap.add_argument("--dry-run", action="store_true", help="download, check and profile the data; no HTTP")
    ap.add_argument("--self-test", action="store_true", help="the self-test only; no data, no HTTP")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        print("self-test OK")
        return 0
    if args.preds and args.vault:
        ap.error("--vault applies to sidecar runs only, not to --preds")
    if args.preds and args.save_preds:
        ap.error("--save-preds applies to sidecar runs only, not to --preds")
    args.vault = args.vault or "per-record"

    recs = pick(fetch(args.split, args.cache), args.language, args.part)
    parsed = [gold_spans(r) for r in recs]
    golds, skipped = [g for g, _ in parsed], sum(n for _, n in parsed)
    meta = {"benchmark": "REDACT", "commit": COMMIT, "split": args.split, "language": args.language,
            "part": args.part, "records": len(recs), "skipped_misaligned": skipped, "detector": args.name}
    if args.dry_run:
        self_test()
        types = Counter(g["type"] for gs in golds for g in gs)
        print(json.dumps(meta), "\nin scope:", sum(n for t, n in types.items() if t in SCOPE), "of", types.total())
        print("self-test OK")
        return 0
    if args.preds:
        preds = load_preds(args.preds.read_text(encoding="utf-8").splitlines(), len(recs))
    elif not args.url:
        print("PSEUDO_URL is not set (or pass --url or --preds); use --dry-run to check the data only",
              file=sys.stderr)
        return 1
    else:
        meta["vault"] = args.vault
        preds = mask_all(args.url, recs, args.user_id, args.vault)
        if args.save_preds:
            rows = [{"record": i, "spans": [{k: s[k] for k in ("start", "end", "kind", "detector")} for s in ps],
                     "failed": False, "mismatches": 0} for i, ps in enumerate(preds)]
            args.save_preds.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    res = score(recs, golds, preds)
    report(res, meta)
    mode = f"-{meta['vault']}" if "vault" in meta else ""
    which = f"-{args.part}" if args.part != "all" else ""
    out = args.out or args.cache / f"run-{args.split}-{args.language}{which}-{args.name}{mode}.json"
    out.write_text(json.dumps({**meta, **res}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
