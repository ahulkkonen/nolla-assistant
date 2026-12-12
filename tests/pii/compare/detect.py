"""Run one open PII model on the REDACT records of a language and write a predictions file for redact.py --preds.

Usage (inside the pa-pii-compare image; run.sh starts it with --network none):
  python -I detect.py --model bardsai --data /data --split sample --out /out/bardsai.jsonl
  python -I detect.py --model bardsai --data /data --split full --part dev --out /out/bardsai.jsonl
  python -I detect.py --self-test     # offsets and failed records; no model

Writes <out>: one JSONL row per record with the spans in UTF-16 offsets, `failed` and `mismatches` (see detect()).
"""

import argparse
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = Path("/models")
GLINER2_LABELS = [
    "person", "full_name", "first_name", "middle_name", "last_name", "date_of_birth",
    "email", "phone_number", "address", "street_address", "city", "state_or_region", "postal_code", "country",
    "government_id", "national_id_number", "passport_number", "drivers_license_number", "license_number", "tax_id",
    "tax_number", "bank_account", "account_number", "routing_number", "iban", "payment_card", "card_number",
    "card_expiry", "card_cvv", "username", "ip_address", "account_id", "sensitive_account_id", "password", "secret",
    "api_key", "access_token", "recovery_code", "sensitive_date", "document_date", "expiration_date",
    "transaction_date",
]


def _load(name: str, path: Path):
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = _load("pii_redact", HERE.parent / "redact.py")


def gliner2():
    from gliner2 import GLiNER2

    model = GLiNER2.from_pretrained(str(MODELS / "gliner2"))

    def run(text: str):
        res = model.extract_entities_long(text, GLINER2_LABELS, threshold=0.5, include_spans=True)
        return [(v["start"], v["end"], label, v["text"]) for label, vs in res["entities"].items() for v in vs]

    return run


def openai():
    from opf import OPF

    model = OPF(model=str(MODELS / "openai" / "original"), device="cpu", output_mode="typed")

    def run(text: str):
        r = model.redact(text)
        if r.warning or r.text != text:
            return None
        return [(s.start, s.end, s.label, s.text) for s in r.detected_spans]

    return run


def bardsai():
    det = _load("pii_detector", MODELS / "bardsai" / "pii_detector.py").PIIDetector(str(MODELS / "bardsai"),
                                                                                   device="cpu")
    return lambda text: [(s["start"], s["end"], s["label"], s["text"]) for s in det.predict(text)]


def helsinki():
    import tldextract.tldextract as tld

    tld.TLD_EXTRACTOR = tld.TLDExtract(cache_dir=None, suffix_list_urls=())
    print(f"tldextract: suffix_list_urls={tld.TLD_EXTRACTOR.suffix_list_urls} cache_dir=None, bundled snapshot",
          file=sys.stderr)
    from text_anonymizer.text_anonymizer import TextAnonymizer, resolve_conflicts_by_score

    ta = TextAnonymizer()

    def run(text: str):
        res = [r for lang in ta.determine_languages(None) for r in ta.analyzer_engine.analyze(text=text, language=lang)]
        res = ta.filter_analyzer_results(resolve_conflicts_by_score(res), None)
        return [(r.start, r.end, r.entity_type, text[r.start:r.end]) for r in res]

    return run


LOADERS = {"gliner2": gliner2, "openai": openai, "bardsai": bardsai, "helsinki": helsinki}


def detect(texts: list[str], run, name: str) -> list[dict]:
    """Rows for redact.py --preds. `run` returns (start, end, label, span text or None) in code points, or None when
    the model changed the text; such a record gets no spans and `failed: true`. `mismatches` counts the spans whose
    mapped surface differs from the model's span text, or is blank when the model gives no span text."""
    rows = []
    for i, text in enumerate(texts):
        spans = run(text)
        ordered = sorted(spans or [], key=lambda x: x[:3])
        out = [{"start": R.H.u16len(text[:s]), "end": R.H.u16len(text[:e]), "kind": label, "detector": name}
               for s, e, label, _ in ordered]
        surfaces = [R.H.surface(text, p) for p in out]
        bad = sum(got != want if want is not None else not got.strip()
                  for got, (*_, want) in zip(surfaces, ordered, strict=True))
        rows.append({"record": i, "spans": out, "failed": spans is None, "mismatches": bad})
    return rows


def self_test() -> None:
    texts = ["😀 Mikko Virtanen, 040 5562190", "ei mitään", "muutettu", "Soita Liisalle"]
    fake = {texts[0]: [(18, 29, "phone", "040 5562190"), (2, 16, "person", "Mikko Virtanen")], texts[1]: [],
            texts[3]: [(5, 6, "person", None), (6, 11, "person", "Liisa"), (5, 13, "person", "Lisalle")]}
    rows = detect(texts, fake.get, "t")
    assert [r["failed"] for r in rows] == [False, False, True, False] and rows[2]["spans"] == []
    assert [r["mismatches"] for r in rows] == [0, 0, 0, 2], rows
    got = [R.H.surface(texts[0], s) for s in rows[0]["spans"]]
    assert got == ["Mikko Virtanen", "040 5562190"], got
    assert rows[0]["spans"][0]["start"] == 3, "code point offsets must become UTF-16 offsets"
    preds = R.load_preds([json.dumps(r) for r in rows], len(texts))
    assert preds[0][1] == {"start": 19, "end": 30, "kind": "phone", "detector": "t"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", choices=LOADERS)
    ap.add_argument("--data", type=Path, default=Path("/data"), help="REDACT cache directory of redact.py")
    ap.add_argument("--split", choices=R.SPLITS, default="sample")
    ap.add_argument("--language", default="FI")
    ap.add_argument("--part", choices=R.PARTS, default="all", help="the same records as redact.py --part")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        self_test()
        print("self-test OK")
        return 0
    if not args.model or not args.out:
        ap.error("--model and --out are required")
    texts = [r["text"] for r in R.pick(R.fetch(args.split, args.data), args.language, args.part)]
    rows = detect(texts, LOADERS[args.model](), args.model)
    args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(json.dumps({"model": args.model, "split": args.split, "part": args.part, "records": len(rows),
                      "failed": sum(r["failed"] for r in rows), "mismatches": sum(r["mismatches"] for r in rows)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
