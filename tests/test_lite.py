"""Lite mode (serverless host): checker and example answers from the HydraDB snapshot, no heavy imports."""

import json
import os
import subprocess
import sys

CODE = r"""
import json, sys
from fastapi.testclient import TestClient
from sebigraph.web import server
c = TestClient(server.app)
info = c.get("/api/info").json()
chk = c.post("/api/check", json={"text": "Policy relies on SEBI/HO/MIRSD/DOP/P/CIR/2022/117 and circular dated May 15, 2024."}).json()
ex = c.get("/api/examples").json()
ask = c.post("/api/ask", json={"question": ex[0], "compare": True})
miss = c.post("/api/ask", json={"question": "Something nobody asked before?", "compare": True})
pilot = c.post("/api/pilot", json={"firm": "Acme", "policies": 3, "email": "a@b.co"})
heavy = sorted(m for m in ("pandas", "numpy", "fastembed", "selfgraph", "openai") if m in sys.modules)
print(json.dumps({"info": info, "found": chk["found"], "statuses": [r["status"] for r in chk["circulars"]],
                  "ask": ask.status_code, "arms": [a["arm"] for a in ask.json()["arms"]],
                  "miss": miss.status_code, "pilot": pilot.status_code, "heavy": heavy}))
"""


def test_lite_mode_serves_checker_and_saved_answers_without_heavy_imports():
    env = {**os.environ, "SEBIGRAPH_MODE": "lite"}
    env.pop("SEBIGRAPH_ALLOW_LLM", None)
    out = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, check=True)
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["info"]["mode"] == "lite" and r["info"]["corpus"] == 728
    assert r["found"] >= 3  # one by number, date candidates for May 15, 2024
    assert r["ask"] == 200 and r["arms"] == ["graph_supersession", "hybrid_rerank"]
    assert r["miss"] == 503 and r["pilot"] == 503
    assert r["heavy"] == []
