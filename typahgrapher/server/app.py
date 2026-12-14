"""Local HTTP API for TypÅHgrapher.

Runs on 127.0.0.1 only.  Nothing leaves the machine: projects autosave to
~/.typahgrapher (override with TYPAHGRAPHER_HOME).  The engine (package
`typah`) has no dependency on this server, so a desktop shell could call
it directly later.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import threading
import time
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))

from typah import __version__, compiler, package  # noqa: E402
from typah import project as P  # noqa: E402
from typah.demo import demo_files  # noqa: E402
from typah.naming import CHARSET_GROUPS, glyph_name_for  # noqa: E402
from typah.svg_import import import_files  # noqa: E402

HOME = Path(os.environ.get("TYPAHGRAPHER_HOME", Path.home() / ".typahgrapher"))
HOME.mkdir(parents=True, exist_ok=True)
AUTOSAVE = HOME / "autosave.ahtype"
MAX_UPLOAD = 60 * 1024 * 1024

app = FastAPI(title="TypÅHgrapher", version=__version__)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])
_lock = threading.Lock()


def _json_safe(o):
    import numpy as np
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_json_safe(v) for v in o]
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    return o


def _expected_pairs(summary):
    names = {gid: g["name"] for gid, g in summary["glyphs"].items()}
    out = {}
    for k, v in summary["pairs"].items():
        a, b = k.split(" ")
        if a in names and b in names:
            out[f"{names[a]} {names[b]}"] = v
    return out


@app.get("/api/health")
def health():
    return {"ok": True, "version": __version__, "home": str(HOME)}


@app.get("/api/charset")
def charset():
    return {"groups": [{"title": t, "chars": c} for t, c in CHARSET_GROUPS]}


def _import_response(result, name="Untitled"):
    glyphs = P.glyphs_from_import(result)
    for g in glyphs:
        g["glyphName"] = glyph_name_for(g["codepoint"]) if g["codepoint"] is not None else None
    return {"mode": result["mode"], "glyphs": glyphs, "notices": result["notices"]}


@app.post("/api/import")
async def import_endpoint(files: list[UploadFile] = File(...)):
    items = []
    total = 0
    for f in files:
        data = await f.read()
        total += len(data)
        if total > MAX_UPLOAD:
            raise HTTPException(413, "Upload too large (max 60 MB).")
        items.append((f.filename or "untitled.svg", data))
    result = import_files(items)
    if not result["shapes"]:
        msgs = [n["message"] for n in result["notices"]] or ["No SVG files found."]
        raise HTTPException(422, " ".join(msgs))
    return _import_response(result)


@app.post("/api/demo")
def demo_endpoint():
    result = import_files(demo_files())
    return _import_response(result)


@app.get("/api/demo/files.zip")
def demo_zip():
    from typah.demo import demo_zip as dz
    return Response(dz(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="ah-demo-grotesk-svgs.zip"'})


@app.post("/api/process")
def process_endpoint(payload: dict = Body(...)):
    """Body: {project, regenerate: 'auto'|'all'|'scope'|'none', scope: [ids], font: bool}"""
    proj = payload.get("project")
    if not proj or proj.get("format") != P.FORMAT:
        raise HTTPException(400, "Not a TypÅHgrapher project.")
    if not P.active_glyphs(proj):
        return {"auto": None, "summary": None, "font": None, "mapping": P.mapping_report(proj)}
    t0 = time.perf_counter()
    try:
        auto, model, summary = P.process(proj, payload.get("regenerate", "auto"), payload.get("scope"))
    except Exception as exc:  # surface engine errors as actionable messages
        raise HTTPException(500, f"Processing failed: {exc}")
    t1 = time.perf_counter()
    font = None
    if payload.get("font", True):
        try:
            font = base64.b64encode(compiler.build(model, "otf")).decode("ascii")
        except Exception as exc:
            raise HTTPException(500, f"Font compilation failed: {exc}")
    t2 = time.perf_counter()
    return JSONResponse(_json_safe({
        "auto": auto, "summary": summary, "font": font, "mapping": P.mapping_report(proj),
        "timing": {"process": round(t1 - t0, 3), "compile": round(t2 - t1, 3)},
    }))


@app.post("/api/validate")
def validate_endpoint(payload: dict = Body(...)):
    proj = payload["project"]
    auto, model, summary = P.process(proj, "none")
    bins = package.build_all(model)
    from typah.validate import validate
    return validate(bins, model, _expected_pairs(summary))


@app.post("/api/export")
def export_endpoint(payload: dict = Body(...)):
    proj = payload["project"]
    fmt = payload.get("format", "package")
    auto, model, summary = P.process(proj, "none")
    if fmt == "package":
        data, report, base = package.export_package(model, summary, _expected_pairs(summary),
                                                    json.dumps(proj).encode() if payload.get("includeProject", True) else None)
        if not report["ok"]:
            return JSONResponse({"error": "Validation failed; nothing was exported.", "report": report}, 422)
        return Response(data, media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{base}.zip"',
                                 "X-Validation": "passed"})
    if fmt in ("otf", "ttf", "woff2"):
        from typah.validate import validate
        data = compiler.build(model, fmt)
        report = validate({fmt: data}, model)
        if not report["ok"]:
            return JSONResponse({"error": "Validation failed; nothing was exported.", "report": report}, 422)
        base = package.file_base(model["meta"])
        mt = {"otf": "font/otf", "ttf": "font/ttf", "woff2": "font/woff2"}[fmt]
        return Response(data, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{base}.{fmt}"'})
    raise HTTPException(400, "Unknown format")


# ----------------------------------------------------------- autosave
@app.get("/api/autosave")
def get_autosave():
    if not AUTOSAVE.exists():
        return {"project": None}
    try:
        data = json.loads(AUTOSAVE.read_text("utf-8"))
        return {"project": data.get("project"), "saved": data.get("saved")}
    except Exception:
        return {"project": None, "error": "Autosave file is unreadable."}


@app.put("/api/autosave")
def put_autosave(payload: dict = Body(...)):
    with _lock:
        tmp = AUTOSAVE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"saved": int(time.time()), "project": payload.get("project")}), "utf-8")
        if AUTOSAVE.exists():
            AUTOSAVE.replace(HOME / "autosave.previous.ahtype")
        tmp.replace(AUTOSAVE)
    return {"ok": True, "saved": int(time.time())}


@app.delete("/api/autosave")
def delete_autosave():
    if AUTOSAVE.exists():
        AUTOSAVE.unlink()
    return {"ok": True}


# ----------------------------------------------------------- static UI
DIST = ROOT / "web" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}")
    def spa(path: str):
        f = DIST / path
        if path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")


def main():
    import uvicorn
    port = int(os.environ.get("PORT", "8765"))
    print(f"TypÅHgrapher running at http://127.0.0.1:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
