"""Download the local embedding model once (then everything runs offline).

Fetches the quantised ONNX export of paraphrase-multilingual-MiniLM-L12-v2 (Apache-2.0,
~230 MB) into ``models/`` by direct file URLs, so no Hugging Face API calls are needed.

Usage: python scripts/download_model.py [--dest models]
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import httpx

REPO = "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q"
FILES = [
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "model_optimized.onnx",
]
BASE = os.environ.get("EMC_LABOPS_MODEL_MIRROR", "https://huggingface.co")


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, default=Path("models"))
    args = ap.parse_args(argv)
    out = args.dest / REPO.split("/")[1]
    out.mkdir(parents=True, exist_ok=True)
    verify: str | bool = (
        os.environ.get("SSL_CERT_FILE") or os.environ.get("REQUESTS_CA_BUNDLE") or True
    )
    with httpx.Client(follow_redirects=True, timeout=120, verify=verify) as client:
        for name in FILES:
            target = out / name
            if target.exists() and target.stat().st_size > 0:
                print(f"have {target}")
                continue
            url = f"{BASE}/{REPO}/resolve/main/{name}"
            with client.stream("GET", url) as r:
                r.raise_for_status()
                tmp = target.with_suffix(target.suffix + ".part")
                with tmp.open("wb") as fh:
                    for chunk in r.iter_bytes(1 << 20):
                        fh.write(chunk)
                tmp.rename(target)
            print(f"got  {target} ({target.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()
