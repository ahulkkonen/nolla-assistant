#!/usr/bin/env bash
# Builds the compare image, runs each PII model on REDACT FI without network, scores every detector with
# redact.py and writes tests/pii/compare/results/<date>-<split>[-<part>].json. See tests/pii/README.md, "Comparison".
# Usage: tests/pii/compare/run.sh [--split sample|full] [--part all|dev|test] [--cache DIR] [--models LIST] [--no-build]
#        (default: sample, all, ~/.cache/nolla-redact, LIST "gliner2 openai bardsai helsinki";
#        --no-build uses the images of an earlier run)
set -euo pipefail
split=sample
part=all
cache="$HOME/.cache/nolla-redact"
build=1
models="gliner2 openai bardsai helsinki"
while [ $# -gt 0 ]; do
  case "$1" in
    --split) split=$2; shift 2 ;;
    --part) part=$2; shift 2 ;;
    --cache) cache=$2; shift 2 ;;
    --models) models=$2; shift 2 ;;
    --no-build) build=0; shift ;;
    *) echo "usage: $0 [--split sample|full] [--part all|dev|test] [--cache DIR] [--models LIST] [--no-build]" >&2; exit 2 ;;
  esac
done
mkdir -p "$cache"
cache=$(cd "$cache" && pwd)
cd "$(dirname "$0")/../../.."
out=$(mktemp -d "${TMPDIR:-/tmp}/pa-pii-compare.XXXXXX")
times=""
net="pa-pii-compare-$$"
side="pa-pii-compare-pseudo-$$"
cleanup() {
  docker rm -f "$side" >/dev/null 2>&1 || true
  docker network rm "$net" >/dev/null 2>&1 || true
}
trap cleanup EXIT

python3 -I tests/pii/redact.py --dry-run --split "$split" --part "$part" --cache "$cache" >/dev/null
if [ "$build" = 1 ]; then
  docker build -f tests/pii/compare/Dockerfile -t pa-pii-compare:dev .
  docker build -f infra/Dockerfile.pseudo -t pseudo-svc:dev .
fi

compare() {
  docker run --rm --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
    --user "$(id -u):$(id -g)" -v "$cache:/data:ro" -v "$out:/out" "$@"
}
for m in $models; do
  echo "== $m"
  start=$SECONDS
  py=python
  [ "$m" = helsinki ] && py=/opt/helsinki/bin/python
  if compare --network none --memory 5g --memory-swap 5g pa-pii-compare:dev \
    "$py" -I detect.py --model "$m" --data /data --split "$split" --part "$part" --out "/out/$m.jsonl"; then
    times="$times $m=$((SECONDS - start))"
    compare --network none pa-pii-compare:dev python -I ../redact.py --split "$split" --part "$part" --cache /data \
      --preds "/out/$m.jsonl" --name "$m" --out "/out/$m.json"
  else
    code=$?
    echo "$m: the model container exited with code $code (137: out of memory); no result" >&2
    echo "detect.py exit code $code" >"$out/$m.error"
  fi
done

docker network create --internal "$net" >/dev/null
docker run -d --name "$side" --network "$net" --network-alias pseudo-svc --cap-drop ALL \
  --security-opt no-new-privileges:true -e "PSEUDO_VAULT_KEY=$(openssl rand -hex 32)" pseudo-svc:dev >/dev/null
for _ in $(seq 150); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$side")" = healthy ] && break
  sleep 2
done
[ "$(docker inspect -f '{{.State.Health.Status}}' "$side")" = healthy ] || { echo "pseudo-svc is not healthy" >&2; exit 1; }
for v in per-record shared; do
  echo "== pseudo-svc $v"
  start=$SECONDS
  compare --network "$net" pa-pii-compare:dev python -I ../redact.py --split "$split" --part "$part" --cache /data \
    --url http://pseudo-svc:8000 --vault "$v" --save-preds "/out/pseudo-svc-$v.jsonl" --out "/out/pseudo-svc-$v.json"
  times="$times pseudo-svc-$v=$((SECONDS - start))"
done

mkdir -p tests/pii/compare/results
rev=$(git rev-parse HEAD)
dirty=$([ -n "$(git status --porcelain)" ] && echo true || echo false)
suffix=$([ "$part" = all ] || echo "-$part")
python3 -I - "$out" "tests/pii/compare/results/$(date -u +%F)-$split$suffix.json" "$models" "$times" "$rev" "$dirty" <<'EOF'
import json, sys
from pathlib import Path
out, dest, models = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3].split()
times = dict(t.split("=") for t in sys.argv[4].split())
pins = {m["name"]: m["revision"] for m in json.loads(Path("tests/pii/compare/models.json").read_text())}
pins |= {f"pseudo-svc-{v}": sys.argv[5] for v in ("per-record", "shared")}
groups = ["in scope", "standard policy", "all types", "PERSON", "HETU valid checksum", "HETU invalid checksum"]
res = {}
for name in ["pseudo-svc-per-record", "pseudo-svc-shared", *models]:
    row = {"revision": pins[name]} | ({"dirty": sys.argv[6] == "true"} if name.startswith("pseudo-svc") else {})
    if (out / f"{name}.error").exists():
        res[name] = row | {"error": (out / f"{name}.error").read_text().strip()}
        continue
    rep = json.loads((out / f"{name}.json").read_text())
    row |= {"leak": {g: rep["leak"].get(g) for g in groups}, "predicted": rep["predicted"],
            "false_positive_pct": rep["false_positive_pct"], "detect_seconds": int(times[name])}
    if name in models:
        preds = [json.loads(line) for line in (out / f"{name}.jsonl").read_text().splitlines()]
        row |= {"failed_records": [p["record"] for p in preds if p["failed"]],
                "span_text_mismatches": sum(p["mismatches"] for p in preds)}
    res[name] = row
rep = json.loads((out / "pseudo-svc-per-record.json").read_text())
doc = {"benchmark": rep["benchmark"], "commit": rep["commit"], "split": rep["split"], "language": rep["language"],
       "part": rep["part"], "records": rep["records"], "detectors": {}}
if dest.exists():
    doc = json.loads(dest.read_text())
doc["part"] = rep["part"]
doc["detectors"] |= res
dest.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
cols = ["in scope", "standard policy", "all types", "PERSON"]
print(f"{'detector (entity leak %)':24}" + "".join(f"{c:>16}" for c in cols) + f"{'FP %':>8}{'seconds':>9}")
for name, r in doc["detectors"].items():
    if "error" in r:
        print(f"{name:24}{r['error']:>64}")
        continue
    print(f"{name:24}" + "".join(f"{(r['leak'][c] or {}).get('entity_leak_pct')!s:>16}" for c in cols)
          + f"{r['false_positive_pct']!s:>8}{r['detect_seconds']!s:>9}")
print(f"results: {dest}")
EOF
echo "full reports (misses, false positives): $out"
