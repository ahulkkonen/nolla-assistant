"""Download every file in models.json to <root>/<name>/<path> and check its SHA-256. Exit 1 on a mismatch.

Usage: python -I fetch.py models.json /models   (the image build runs it; see Dockerfile)
"""

import hashlib
import json
import sys
import urllib.request
from pathlib import Path


def url(model: dict, f: dict) -> str:
    return f.get("url") or f"https://huggingface.co/{model['repo']}/resolve/{model['revision']}/{f['path']}"


def fetch(model: dict, f: dict, root: Path) -> bool:
    dest = root / model["name"] / f["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with urllib.request.urlopen(url(model, f), timeout=300) as resp, dest.open("wb") as out:
        while chunk := resp.read(1 << 20):
            h.update(chunk)
            out.write(chunk)
    if h.hexdigest() != f["sha256"]:
        dest.unlink()
        print(f"{model['name']}/{f['path']}: sha256 {h.hexdigest()} does not match {f['sha256']}", file=sys.stderr)
        return False
    print(f"{model['name']}/{f['path']}: ok")
    return True


def main() -> int:
    manifest, root = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")), Path(sys.argv[2])
    return 0 if all(fetch(m, f, root) for m in manifest for f in m["files"]) else 1


if __name__ == "__main__":
    sys.exit(main())
