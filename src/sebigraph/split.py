"""Pre-registered dev/test split of golden_v7.

Stratified by task_type with a fixed seed. Written once to data/split.json and committed
before any retrieval tuning. Tuning reads dev only; test runs once per frozen config.
"""

from __future__ import annotations

import json
import random

from . import data
from .config import DATA, DEV_FRACTION, SPLIT_SEED

SPLIT_PATH = DATA / "split.json"


def make_split() -> dict:
    g = data.golden()
    assert g["id"].is_unique, "golden ids must be unique"
    rng = random.Random(SPLIT_SEED)
    dev, test = [], []
    for task in sorted(g["task_type"].unique()):
        ids = sorted(g.loc[g["task_type"] == task, "id"])
        rng.shuffle(ids)
        n_dev = max(1, round(len(ids) * DEV_FRACTION))
        dev += ids[:n_dev]
        test += ids[n_dev:]
    manifest = data.download()
    return {
        "seed": SPLIT_SEED,
        "golden_sha256": manifest["golden"],
        "dev": sorted(dev),
        "test": sorted(test),
    }


def write_split() -> dict:
    if SPLIT_PATH.exists():
        existing = json.loads(SPLIT_PATH.read_text())
        if existing != make_split():
            raise RuntimeError("split.json differs from the regenerated split; it is pre-registered, do not change it")
        return existing
    split = make_split()
    SPLIT_PATH.write_text(json.dumps(split, indent=1) + "\n")
    return split


def ids(name: str) -> list[str]:
    split = json.loads(SPLIT_PATH.read_text()) if SPLIT_PATH.exists() else write_split()
    if name == "all":
        return split["dev"] + split["test"]
    return split[name]
