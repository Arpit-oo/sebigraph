"""Assemble the Vercel deployment (deploy/_vercel): the web app in lite mode, the HydraDB graph snapshot
and the benchmark report. No index, models or data files; the bundle is well under 1 MB. Nothing is uploaded.

    uv run python -m sebigraph.web.snapshot     # refresh the snapshot from HydraDB first (needs it up)
    uv run python deploy/vercel_stage.py
    cd deploy/_vercel && vercel deploy --prod
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deploy" / "_vercel"

ENTRY = '''"""Vercel entry: the SEBIGraph app in lite mode (see sebigraph/web/snapshot.py)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
os.environ.setdefault("SEBIGRAPH_MODE", "lite")
os.environ.setdefault("SEBIGRAPH_PROXY_HOPS", "1")  # Vercel overwrites X-Forwarded-For with the client address

from sebigraph.web.server import app  # noqa: E402,F401
'''

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for p in OUT.iterdir():  # keep .vercel (the project link) between stagings
        if p.name != ".vercel":
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    shutil.copytree(ROOT / "src" / "sebigraph", OUT / "src" / "sebigraph",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (OUT / "benchmark" / "results").mkdir(parents=True)
    shutil.copy2(ROOT / "benchmark" / "results" / "answers_test.json", OUT / "benchmark" / "results")
    # Vercel's FastAPI support finds `app` in a root app.py and routes every path to it.
    (OUT / "app.py").write_text(ENTRY, encoding="utf-8")
    (OUT / ".python-version").write_text("3.12\n", encoding="utf-8")
    (OUT / "requirements.txt").write_text("fastapi==0.168.0\npydantic==2.14.4\npypdf==7.4.0\n", encoding="utf-8")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e3
    print(f"staged {OUT} ({size:.0f} kB)")


if __name__ == "__main__":
    main()
