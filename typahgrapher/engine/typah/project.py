"""Project document and the processing pipeline.

The project is a plain JSON document.  It keeps three layers apart:

  glyphs     imported source outlines + mapping (+ explicit adjustments)
  auto       the last automatic result (placement, metrics, spacing,
             kerning, classes, review flags) — always regenerable
  overrides  manual edits; never touched by regeneration unless the user
             explicitly asks to clear them

resolve() merges the layers into a font model that the compiler turns
into binaries and the UI shows.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
import uuid

import numpy as np

from . import naming
from .kerning import build_classes, compute_pairs, to_class_kerning
from .outlines import bounds, is_empty, path_to_d
from .placement import place, placed_path
from .profiles import Grid, scan
from .spacing import space_glyph, targets, vertical_metrics, word_space

FORMAT = "typahgrapher-project"
VERSION = 1


def new_id(prefix="g"):
    return prefix + uuid.uuid4().hex[:8]


def default_project(name="Untitled"):
    return {
        "format": FORMAT,
        "version": VERSION,
        "id": new_id("p"),
        "name": name,
        "created": int(time.time()),
        "meta": {"family": name if name != "Untitled" else "Untitled Sans", "style": "Regular",
                 "weightClass": 400, "designer": "", "copyright": "", "version": "1.000",
                 "italicAngle": 0, "manufacturer": "", "license": ""},
        "import": {"mode": None, "notices": []},
        "glyphs": [],
        "settings": {
            "upm": 1000,
            "capHeight": None,
            "spacing": {"preset": "text", "amount": 0, "wordSpace": None,
                        "figures": "proportional", "linkAccents": True},
            "kerning": {"enabled": True, "strength": 100, "minClearance": None},
            "metrics": {},
        },
        "overrides": {"glyphs": {}, "pairs": {}, "classPairs": {}, "classes": {}},
        "auto": None,
    }


def glyphs_from_import(result: dict) -> list[dict]:
    out = []
    for s in result["shapes"]:
        d = s.as_dict() if hasattr(s, "as_dict") else s
        mp = naming.map_name(d["name"])
        out.append({
            "id": new_id(),
            "codepoint": mp["codepoint"],
            "mapConfidence": mp["confidence"],
            "mapReason": mp["reason"],
            "source": {"name": d["name"], "file": d["source"]},
            "d": d["d"],
            "frame": d["frame"],
            "artboard": d.get("artboard"),
            "warnings": d["warnings"],
            "adjust": {"scale": 1.0, "dy": 0},
            "include": True,
        })
    return out


def mapping_report(project: dict) -> dict:
    """Missing characters, duplicates, unmapped and ambiguous glyphs."""
    seen: dict[int, list] = {}
    unmapped, ambiguous = [], []
    for g in project["glyphs"]:
        if not g.get("include", True):
            continue
        cp = g.get("codepoint")
        if cp is None:
            unmapped.append(g["id"])
            continue
        seen.setdefault(cp, []).append(g["id"])
        if g.get("mapConfidence") == "likely":
            ambiguous.append(g["id"])
    duplicates = {hex(cp): ids for cp, ids in seen.items() if len(ids) > 1}
    present = set(seen)
    groups = []
    for title, chars in naming.CHARSET_GROUPS:
        missing = [c for c in chars if ord(c) not in present]
        groups.append({"title": title, "total": len(chars), "present": len(chars) - len(missing),
                       "missing": missing})
    missing_essential = sorted(c for c in naming.ESSENTIAL if ord(c) not in present)
    return {"unmapped": unmapped, "ambiguous": ambiguous, "duplicates": duplicates,
            "groups": groups, "missingEssential": missing_essential}


def active_glyphs(project: dict) -> list[dict]:
    """Glyphs that go into the font: included, mapped, non-empty, first of duplicates."""
    used = set()
    out = []
    for g in project["glyphs"]:
        if not g.get("include", True) or g.get("codepoint") is None or not g.get("d"):
            continue
        if g["codepoint"] in used or g["codepoint"] == 0x20:
            continue
        if any(w.get("code") == "empty" for w in g.get("warnings", [])):
            continue
        used.add(g["codepoint"])
        out.append(g)
    return out


# ------------------------------------------------------------- auto layer
def _auto_inputs_hash(project, glyphs):
    s = project["settings"]
    h = hashlib.sha1()
    from . import __version__
    h.update(json.dumps({"engine": __version__ + "-k2", "settings": s, "glyphs": [(g["id"], g["codepoint"], g["d"][:200], len(g["d"]),
                                                     g.get("adjust")) for g in glyphs]},
                        sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def _placed(project, glyphs, placement):
    out = {}
    scale = placement["scale"]
    for g in glyphs:
        pl = placement["glyphs"].get(g["id"])
        if pl is None:
            continue
        p = placed_path(g["d"], scale, pl["baseline"], g.get("adjust"))
        if is_empty(p):
            continue
        b = bounds(p)
        cp = g["codepoint"]
        out[g["id"]] = {"id": g["id"], "path": p, "bbox": b, "codepoint": cp, "char": chr(cp),
                        "category": naming.category(cp) if naming.base_letter(cp) is None
                        else naming.category(naming.base_letter(cp))}
    return out


def generate_auto(project: dict, scope=None, previous: dict | None = None) -> dict:
    """Run placement, metrics, spacing and kerning.

    scope: None for everything, or an iterable of glyph ids whose automatic
    values should be recomputed while everything else stays as it was."""
    settings = project["settings"]
    upm = int(settings.get("upm") or 1000)
    glyphs = active_glyphs(project)
    prev = previous or project.get("auto") or {}
    partial = scope is not None and prev.get("placement")
    scope = set(scope or [])

    cap_t = settings.get("capHeight") or round(0.7 * upm)
    fresh = place([{"id": g["id"], "codepoint": g["codepoint"], "d": g["d"], "frame": g.get("frame")}
                   for g in glyphs], upm, cap_t)
    if partial:
        placement = copy.deepcopy(prev["placement"])
        for gid in list(placement["glyphs"]):
            if gid not in {g["id"] for g in glyphs}:
                placement["glyphs"].pop(gid)
        for g in glyphs:
            if g["id"] in scope or g["id"] not in placement["glyphs"]:
                if g["id"] in fresh["glyphs"]:
                    placement["glyphs"][g["id"]] = fresh["glyphs"][g["id"]]
        placement["estimated"] = sum(1 for r in placement["glyphs"].values() if r["confidence"] == "estimated")
        placement["needsCalibration"] = placement["estimated"] > 0
    else:
        placement = fresh

    placed = _placed(project, glyphs, placement)
    metrics = vertical_metrics(placed, upm)
    for k, v in (settings.get("metrics") or {}).items():
        if v not in (None, "") and k in ("capHeight", "xHeight"):
            metrics[k] = int(v)

    sp_settings = dict(settings["spacing"])
    tw = targets(placed, metrics, sp_settings)
    ymin = min((g["bbox"][1] for g in placed.values()), default=-200) - 20
    ymax = max((g["bbox"][3] for g in placed.values()), default=800) + 20
    step = upm / 250.0
    grid = Grid(ymin, ymax, step)
    for g in placed.values():
        g["left"], g["right"] = scan(g["path"], grid, tol=upm / 600)

    prev_sp = prev.get("glyphs", {}) if partial else {}
    spacing = {}
    for gid, g in placed.items():
        if partial and gid not in scope and gid in prev_sp:
            spacing[gid] = prev_sp[gid]
        else:
            spacing[gid] = space_glyph(g, grid, metrics, tw)

    auto = {
        "hash": _auto_inputs_hash(project, glyphs),
        "generated": int(time.time()),
        "placement": placement,
        "metrics": metrics,
        "targets": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in tw.items()},
        "glyphs": spacing,
        "pairs": {},
        "flags": {},
        "classes": {"left": {}, "right": {}},
        "space": 0,
    }
    # spacing as resolved (manual sidebearings count for kerning)
    res = resolve_spacing(project, auto, placed)
    auto["space"] = word_space({gid: r["adv"] for gid, r in res.items()}, placed, metrics, sp_settings)

    kern_set = dict(settings["kerning"])
    kern_set["preset"] = sp_settings.get("preset", "text")
    kern_set["kernStrength"] = kern_set.get("strength", 100)
    kern_set["figures"] = sp_settings.get("figures", "proportional")
    kg = []
    for gid, g in placed.items():
        r = res[gid]
        kg.append({"id": gid, "category": g["category"], "left": g["left"], "right": g["right"],
                   "lsb": r["lsb"] - g["bbox"][0], "adv": r["adv"], "codepoint": g["codepoint"]})
    pairs, flags = compute_pairs(kg, tw, metrics, kern_set, step)
    if partial:
        old_p, old_f = prev.get("pairs", {}), prev.get("flags", {})
        for k, v in old_p.items():
            a, b = k.split(" ")
            if a not in scope and b not in scope and a in placed and b in placed:
                pairs.setdefault(k, v)
        merged_p = {}
        merged_f = {}
        for k, v in pairs.items():
            a, b = k.split(" ")
            if a in scope or b in scope:
                merged_p[k] = v
                if k in flags:
                    merged_f[k] = flags[k]
            elif k in old_p:
                merged_p[k] = old_p[k]
                if k in old_f:
                    merged_f[k] = old_f[k]
        pairs, flags = merged_p, merged_f
    auto["pairs"] = pairs
    auto["flags"] = flags
    auto["classes"] = build_classes(kg, metrics, tw)
    return auto


# ------------------------------------------------------------- resolution
def _accent_links(placed):
    """Accented letters inherit the sidebearings of their base letter when
    the base body is the same width (Å ← A)."""
    by_cp = {g["codepoint"]: gid for gid, g in placed.items()}
    links = {}
    for gid, g in placed.items():
        b = naming.base_letter(g["codepoint"])
        if b and b != g["codepoint"] and b in by_cp:
            bg = placed[by_cp[b]]
            w1 = g["bbox"][2] - g["bbox"][0]
            w0 = bg["bbox"][2] - bg["bbox"][0]
            if abs(w1 - w0) <= max(2.0, 0.03 * w0) and abs(g["bbox"][0] - bg["bbox"][0]) < 2:
                links[gid] = by_cp[b]
    return links


def resolve_spacing(project, auto, placed):
    ov = project["overrides"]["glyphs"]
    links = _accent_links(placed) if project["settings"]["spacing"].get("linkAccents", True) else {}
    ids_by_char = {g["char"]: gid for gid, g in placed.items()}
    out = {}

    def side(gid, which, depth=0):
        o = ov.get(gid, {})
        if o.get(which) is not None:
            return int(o[which]), "manual"
        link = o.get("linkLeft" if which == "lsb" else "linkRight")
        if link and depth < 4:
            target = link if link in placed else ids_by_char.get(link)
            if target and target != gid:
                return side(target, which, depth + 1)[0], "linked"
        if gid in links and depth < 4:
            return side(links[gid], which, depth + 1)[0], "linked"
        a = auto["glyphs"].get(gid, {"lsb": 0, "rsb": 0})
        return int(a[which]), "auto"

    for gid, g in placed.items():
        w = g["bbox"][2] - g["bbox"][0]
        lsb, ls = side(gid, "lsb")
        rsb, rs = side(gid, "rsb")
        o = ov.get(gid, {})
        adv = int(round(lsb + w + rsb))
        if o.get("advance") is not None:
            adv = int(o["advance"])
            rsb = adv - lsb - int(round(w))
            rs = "manual"
        out[gid] = {"lsb": lsb, "rsb": rsb, "adv": max(0, adv), "width": int(round(w)),
                    "src": {"lsb": ls, "rsb": rs}}
    # tabular figures
    if project["settings"]["spacing"].get("figures") == "tabular":
        figs = [gid for gid, g in placed.items() if g["category"] == "figure" and g["char"].isdigit()]
        if figs:
            tab = max(out[f]["adv"] for f in figs)
            for f in figs:
                if out[f]["src"]["lsb"] == "manual" or out[f]["src"]["rsb"] == "manual":
                    continue
                w = out[f]["width"]
                out[f]["lsb"] = (tab - w) // 2
                out[f]["rsb"] = tab - w - out[f]["lsb"]
                out[f]["adv"] = tab
                out[f]["src"] = {"lsb": "tabular", "rsb": "tabular"}
    return out


def resolve_kerning(project, auto, ids):
    """Final flat pair table with value sources."""
    k = project["settings"]["kerning"]
    ov = project["overrides"]
    final: dict[str, int] = {}
    source: dict[str, str] = {}
    if k.get("enabled", True):
        for key, v in auto.get("pairs", {}).items():
            a, b = key.split(" ")
            if a in ids and b in ids:
                final[key] = v
                source[key] = "auto"
    classes = effective_classes(project, auto, ids)
    left_of = {m: key for key, mem in classes["left"].items() for m in mem}
    right_of = {m: key for key, mem in classes["right"].items() for m in mem}
    for key, v in ov.get("classPairs", {}).items():
        a, b = key.split(" ")
        for la in classes["left"].get(a, []):
            for rb in classes["right"].get(b, []):
                final[f"{la} {rb}"] = int(v)
                source[f"{la} {rb}"] = "class"
    for key, o in ov.get("pairs", {}).items():
        a, b = key.split(" ")
        if a not in ids or b not in ids:
            continue
        if o.get("exclude"):
            final[key] = 0
            source[key] = "excluded"
        elif o.get("value") is not None:
            final[key] = int(o["value"])
            source[key] = "manual"
    final = {k_: v for k_, v in final.items() if v != 0 or source.get(k_) == "excluded"}
    return final, source, classes, left_of, right_of


def effective_classes(project, auto, ids):
    cls = copy.deepcopy(auto.get("classes") or {"left": {}, "right": {}})
    for side in ("left", "right"):
        for key in list(cls[side]):
            cls[side][key] = [m for m in cls[side][key] if m in ids]
            if not cls[side][key]:
                del cls[side][key]
        # glyphs not in any class get their own
        members = {m for v in cls[side].values() for m in v}
        for gid in ids:
            if gid not in members:
                cls[side][gid] = [gid]
    for gid, o in project["overrides"].get("classes", {}).items():
        if gid not in ids:
            continue
        for side in ("left", "right"):
            if side not in o:
                continue
            target = o[side] or gid
            for key in list(cls[side]):
                if gid in cls[side][key]:
                    cls[side][key].remove(gid)
                    if not cls[side][key]:
                        del cls[side][key]
            if target not in cls[side]:
                # target may be a glyph inside another class: join that class
                host = next((k for k, v in cls[side].items() if target in v), None)
                target = host or target
                cls[side].setdefault(target, [])
            cls[side][target].append(gid)
    return cls


def resolve(project: dict, auto: dict | None = None):
    """Merge auto + overrides into a compilable font model and UI summary."""
    auto = auto or project.get("auto")
    if not auto:
        raise ValueError("No automatic layer yet; run generate_auto first.")
    settings = project["settings"]
    upm = int(settings.get("upm") or 1000)
    glyphs = active_glyphs(project)
    placed = _placed(project, glyphs, auto["placement"])
    spacing = resolve_spacing(project, auto, placed)
    ids = set(placed)

    # vertical metrics
    m = dict(auto["metrics"])
    mo = settings.get("metrics") or {}
    for k in ("ascender", "descender", "lineGap", "capHeight", "xHeight", "winAscent", "winDescent"):
        if mo.get(k) not in (None, ""):
            m[k] = int(mo[k])
    y_max = max((g["bbox"][3] for g in placed.values()), default=m["ascender"])
    y_min = min((g["bbox"][1] for g in placed.values()), default=m["descender"])
    warnings = []
    auto_win_a = int(np.ceil(max(y_max, m["ascender"])))
    auto_win_d = int(np.ceil(max(-y_min, -m["descender"])))
    m.setdefault("winAscent", auto_win_a)
    m.setdefault("winDescent", auto_win_d)
    if mo.get("winAscent") in (None, ""):
        m["winAscent"] = auto_win_a
    if mo.get("winDescent") in (None, ""):
        m["winDescent"] = auto_win_d
    if m["winAscent"] < y_max:
        hi = [g["char"] for g in placed.values() if g["bbox"][3] > m["winAscent"]]
        warnings.append({"level": "warning", "code": "clip-top",
                         "message": f"Windows will clip the top of {''.join(hi[:12])} (win ascent {m['winAscent']} < {int(y_max)})."})
    if m["winDescent"] < -y_min:
        lo = [g["char"] for g in placed.values() if g["bbox"][1] < -m["winDescent"]]
        warnings.append({"level": "warning", "code": "clip-bottom",
                         "message": f"Windows will clip the bottom of {''.join(lo[:12])} (win descent {m['winDescent']} < {int(-y_min)})."})
    if y_max > m["ascender"] + m["lineGap"] * 0.5 + 0.02 * upm:
        warnings.append({"level": "info", "code": "tall-glyphs",
                         "message": "Some glyphs (often accented capitals) rise above the ascender; at tight line spacing lines may touch."})
    m["unitsPerEm"] = upm

    space = settings["spacing"].get("wordSpace")
    space = int(space) if space not in (None, "") else int(auto.get("space") or round(0.25 * upm))

    # glyph list in font order
    model_glyphs = []
    from .compiler import notdef_path
    nd_adv = round(upm * 0.5)
    model_glyphs.append({"name": ".notdef", "unicodes": [], "adv": nd_adv,
                         "path": notdef_path(upm, m["capHeight"], nd_adv)})
    import pathops
    model_glyphs.append({"name": "space", "unicodes": [0x20, 0xA0], "adv": space, "path": pathops.Path()})
    names = {}
    used_names = {".notdef", "space"}
    for g in sorted(glyphs, key=lambda g: g["codepoint"]):
        if g["id"] not in placed:
            continue
        p = placed[g["id"]]
        s = spacing[g["id"]]
        nm = naming.glyph_name_for(g["codepoint"])
        if nm in used_names:
            nm = nm + "." + g["id"]
        used_names.add(nm)
        names[g["id"]] = nm
        shift = s["lsb"] - p["bbox"][0]
        path = p["path"].transform(1, 0, 0, 1, shift, 0)
        model_glyphs.append({"name": nm, "unicodes": [g["codepoint"]], "adv": s["adv"], "path": path,
                             "id": g["id"]})

    final, source, classes, left_of, right_of = resolve_kerning(project, auto, ids)
    class_pairs, exceptions, _, _ = to_class_kerning(final, classes, list(ids))

    def nm_pairs(d):
        return {f"{names[k.split(' ')[0]]} {names[k.split(' ')[1]]}": v for k, v in d.items()
                if k.split(" ")[0] in names and k.split(" ")[1] in names}

    kerning = {
        "classesLeft": {names[k]: [names[x] for x in v] for k, v in classes["left"].items() if k in names},
        "classesRight": {names[k]: [names[x] for x in v] for k, v in classes["right"].items() if k in names},
        "classPairs": nm_pairs(class_pairs),
        "exceptions": nm_pairs(exceptions),
    }
    model = {"meta": project["meta"], "metrics": m, "glyphs": model_glyphs, "kerning": kerning}

    summary = {
        "metrics": m,
        "space": space,
        "warnings": warnings,
        "glyphs": {
            gid: {**spacing[gid], "name": names.get(gid), "bbox": [round(v) for v in placed[gid]["bbox"]],
                  "d": path_to_d(placed[gid]["path"].transform(1, 0, 0, 1, spacing[gid]["lsb"] - placed[gid]["bbox"][0], 0))}
            for gid in placed
        },
        "pairs": final,
        "pairSource": source,
        "classes": classes,
        "leftOf": left_of,
        "rightOf": right_of,
        "classPairCount": len(class_pairs),
        "exceptionCount": len(exceptions),
    }
    return model, summary


def process(project: dict, regenerate="auto", scope=None):
    """Ensure the auto layer is current, then resolve.

    regenerate: 'auto' (only if inputs changed), 'all', 'scope', 'none'."""
    glyphs = active_glyphs(project)
    auto = project.get("auto")
    h = _auto_inputs_hash(project, glyphs)
    if regenerate == "all" or not auto:
        auto = generate_auto(project)
    elif regenerate == "scope" and scope:
        auto = generate_auto(project, scope=scope, previous=auto)
    elif regenerate == "auto" and auto.get("hash") != h:
        auto = generate_auto(project)
    project["auto"] = auto
    model, summary = resolve(project, auto)
    return auto, model, summary
