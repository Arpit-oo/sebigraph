"""Compare live benchmark/results against the committed copies, ignoring latency fields.

Latency is wall-clock and changes on every run; every other field must match exactly.
Exit 1 on any non-latency difference.
"""
import csv
import io
import json
import subprocess
import sys
from pathlib import Path

RESULTS = Path("benchmark/results")


def committed(path: Path) -> str | None:
    out = subprocess.run(["git", "show", f"HEAD:{path.as_posix()}"], capture_output=True, text=True, check=False)
    return out.stdout if out.returncode == 0 else None


def is_latency(key: str) -> bool:
    return key.endswith("_ms") or key.startswith("latency") or key in {"p50", "p95"}


def strip(obj):
    if isinstance(obj, dict):
        return {k: strip(v) for k, v in obj.items() if not is_latency(k)}
    if isinstance(obj, list):
        return [strip(v) for v in obj]
    return obj


def rows(text: str) -> list[dict]:
    return [{k: v for k, v in r.items() if not is_latency(k)} for r in csv.DictReader(io.StringIO(text))]


def main() -> int:
    bad = []
    for path in sorted(RESULTS.rglob("*")):
        if not path.is_file() or path.suffix not in {".json", ".csv"}:
            continue
        old = committed(path)
        if old is None:
            continue
        new = path.read_text(encoding="utf-8")
        if path.suffix == ".json":
            same = strip(json.loads(old)) == strip(json.loads(new))
        else:
            same = rows(old) == rows(new)
        if not same:
            bad.append(path.as_posix())
    for p in bad:
        print("DRIFT", p)
    print(f"{len(bad)} file(s) drifted outside latency fields")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
