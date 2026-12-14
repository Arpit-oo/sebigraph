"""Assemble the Hugging Face Space folder (deploy/_space): Dockerfile at its root, the package,
the pinned data and the prebuilt retrieval indexes. Nothing is uploaded here.

    uv run python deploy/stage.py            # build deploy/_space
    docker build -t sebigraph-space deploy/_space && docker run -p 7860:7860 -e OPENAI_API_KEY=... sebigraph-space
"""

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "deploy" / "_space"

SPACE_README = """---
title: SEBIGraph
emoji: 📜
colorFrom: blue
colorTo: green
sdk: docker
app_port: 7860
pinned: false
license: mit
short_description: Which SEBI circular is in force, with the path that proves it
---

Hosted demo of SEBIGraph (HydraDB + SelfGraph). Source, benchmark harness and results: see the GitHub repo.
"""


def copy(src: str, dst: str | None = None) -> None:
    s, d = ROOT / src, OUT / (dst or src)
    d.parent.mkdir(parents=True, exist_ok=True)
    if s.is_dir():
        shutil.copytree(s, d, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    else:
        shutil.copy2(s, d)


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    for f in ["pyproject.toml", "uv.lock", "src", "data/split.json", "data/index/bm25",
              "data/index/dense-BAAI__bge-small-en-v1.5.npy", "benchmark/results/answers_test.json",
              "benchmark/llm_cache"]:  # saved replies: example questions answer with no key or budget
        copy(f)
    for p in (ROOT / "data" / "raw").glob("*"):
        if p.is_file():
            copy(f"data/raw/{p.name}")
    copy("deploy/Dockerfile", "Dockerfile")
    copy("deploy/start.sh", "start.sh")
    for name in ("Dockerfile", "start.sh"):  # a Windows checkout may have CRLF; bash in the container needs LF
        f = OUT / name
        f.write_bytes(f.read_bytes().replace(b"\r\n", b"\n"))
    (OUT / "README.md").write_text(SPACE_README, encoding="utf-8")
    size = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file()) / 1e6
    print(f"staged {OUT} ({size:.0f} MB)")


if __name__ == "__main__":
    main()
