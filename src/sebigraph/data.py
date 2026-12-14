"""Download the pinned SEBI circulars dataset and load it."""

from __future__ import annotations

import hashlib
import json
from functools import cache

import httpx
import pandas as pd

from .config import HF_DATASET, HF_FILES, HF_REVISION, RAW


def _url(path: str) -> str:
    return f"https://huggingface.co/datasets/{HF_DATASET}/resolve/{HF_REVISION}/{path}"


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def download(force: bool = False) -> dict[str, str]:
    """Fetch every pinned file once; record and verify SHA-256 in data/raw/MANIFEST.json."""
    RAW.mkdir(parents=True, exist_ok=True)
    manifest_path = RAW / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    for name, path in HF_FILES.items():
        dest = RAW / f"{name}.parquet"
        if force or not dest.exists():
            part = dest.with_suffix(".part")  # an interrupted download never leaves a truncated parquet
            with httpx.stream("GET", _url(path), follow_redirects=True, timeout=120) as r:
                r.raise_for_status()
                with open(part, "wb") as f:
                    f.writelines(r.iter_bytes())
            part.replace(dest)
        digest = sha256(dest)
        if name in manifest and manifest[name] != digest:
            raise RuntimeError(f"{dest} SHA-256 changed: {digest} != {manifest[name]}")
        manifest[name] = digest
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


@cache
def load(name: str) -> pd.DataFrame:
    path = RAW / f"{name}.parquet"
    if not path.exists():
        download()
    return pd.read_parquet(path)


def chunks() -> pd.DataFrame:
    df = load("chunks")
    return df[df["text"].fillna("").str.strip().str.len() > 0].reset_index(drop=True)


def golden() -> pd.DataFrame:
    return load("golden")
