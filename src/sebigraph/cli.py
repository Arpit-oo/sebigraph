"""Small entry point: `python -m sebigraph.cli data|split`."""

from __future__ import annotations

import json
import sys

from . import data, split


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "help"
    if cmd == "data":
        print(json.dumps(data.download(), indent=1))
    elif cmd == "split":
        s = split.write_split()
        print(f"dev={len(s['dev'])} test={len(s['test'])} golden_sha256={s['golden_sha256']}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
