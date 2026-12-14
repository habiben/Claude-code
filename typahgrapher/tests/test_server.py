import base64
import io
import zipfile

from fastapi.testclient import TestClient


def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TYPAHGRAPHER_HOME", str(tmp_path))
    import importlib
    import server.app as appmod
    importlib.reload(appmod)
    return TestClient(appmod.app), appmod


def test_full_http_path(tmp_path, monkeypatch):
    c, appmod = client(tmp_path, monkeypatch)
    from typah.demo import demo_zip
    r = c.post("/api/import", files=[("files", ("demo.zip", demo_zip(), "application/zip"))])
    assert r.status_code == 200
    data = r.json()
    from typah import project as P
    proj = P.default_project("Http Test")
    proj["glyphs"] = data["glyphs"]
    r = c.post("/api/process", json={"project": proj, "regenerate": "all"})
    assert r.status_code == 200
    out = r.json()
    font = base64.b64decode(out["font"])
    assert font[:4] == b"OTTO"
    proj["auto"] = out["auto"]
    r = c.post("/api/export", json={"project": proj, "format": "package"})
    assert r.status_code == 200 and r.headers["x-validation"] == "passed"
    names = zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert any(n.endswith(".woff2") for n in names)
    r = c.put("/api/autosave", json={"project": proj})
    assert r.json()["ok"]
    assert c.get("/api/autosave").json()["project"]["name"] == "Http Test"


def test_rejects_ai_files(tmp_path, monkeypatch):
    c, _ = client(tmp_path, monkeypatch)
    r = c.post("/api/import", files=[("files", ("logo.ai", b"%PDF-1.5", "application/postscript"))])
    assert r.status_code == 422 and "not supported" in r.json()["detail"]
