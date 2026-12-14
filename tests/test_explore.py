"""Circular explorer, search and file upload, against the lite (snapshot) app."""

import io
import json
import os
import subprocess
import sys
import zipfile

CODE = r"""
import base64, json, sys
from fastapi.testclient import TestClient
from sebigraph.web import server
from sebigraph.web.snapshot import load
c = TestClient(server.app)
g = load()["graph"]
old = next(k for k, v in sorted(g.items()) if v["direct"])  # retired by a direct edge
new = g[old]["direct"][0]
spaced = old.lower().replace("/", " / ")  # user-typed: case and spacing differ
d = c.get("/api/circular", params={"n": spaced}).json()
back = c.get("/api/circular", params={"n": new}).json()
files = json.loads(sys.stdin.read())
up = {k: c.post("/api/check-file", content=base64.b64decode(v)) for k, v in files.items()}
print(json.dumps({
    "old": old, "new": new, "resolved": d["circular"], "replaced_by": [x["circular"] for x in d["replaced_by"]],
    "new_replaces": [x["circular"] for x in back["replaces"]],
    "missing": c.get("/api/circular", params={"n": "SEBI/XX/2099/1"}).status_code,
    "search_number": [x["circular"] for x in c.get("/api/search", params={"q": old[-12:]}).json()],
    "search_words": len(c.get("/api/search", params={"q": "mutual fund"}).json()),
    "search_short": c.get("/api/search", params={"q": "ab"}).json(),
    "upload": {k: (r.status_code, [x["circular"] for x in r.json().get("circulars", [])] if r.status_code == 200 else r.json()["detail"])
               for k, r in up.items()},
}))
"""

NUM = "SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/90"


def tiny_pdf(text: str) -> bytes:
    stream = f"BT /F1 9 Tf 10 100 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 200] /Contents 4 0 R "
             b"/Resources << /Font << /F1 5 0 R >> >> >>"),
            b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offs = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offs)
    return out + b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)


def tiny_docx(text_runs: list[str]) -> bytes:
    runs = "".join(f"<w:r><w:t>{t}</w:t></w:r>" for t in text_runs)
    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f"<w:body><w:p>{runs}</w:p></w:body></w:document>")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_explorer_search_and_upload():
    import base64

    files = {
        "txt": f"Onboarding follows {NUM}.".encode(),
        "docx": tiny_docx(["Onboarding follows SEBI/HO/MIRSD/", "MIRSD-PoD/P/CIR/2025/90", " for brokers."]),
        "pdf": tiny_pdf(f"Onboarding follows {NUM}."),
        "empty_zip": tiny_docx([])[:30],
    }
    env = {**os.environ, "SEBIGRAPH_MODE": "lite"}
    env.pop("SEBIGRAPH_ALLOW_LLM", None)
    out = subprocess.run([sys.executable, "-c", CODE], env=env, capture_output=True, text=True, check=True,
                         input=json.dumps({k: base64.b64encode(v).decode() for k, v in files.items()}))
    r = json.loads(out.stdout.strip().splitlines()[-1])
    assert r["resolved"] == r["old"] and r["new"] in r["replaced_by"]
    assert r["old"] in r["new_replaces"]  # the reverse edge is listed on the newer circular
    assert r["missing"] == 404
    assert r["old"] in r["search_number"] and r["search_words"] > 0 and r["search_short"] == []
    for kind in ("txt", "docx", "pdf"):
        assert r["upload"][kind] == [200, [NUM]], (kind, r["upload"][kind])
    assert r["upload"]["empty_zip"][0] == 422
