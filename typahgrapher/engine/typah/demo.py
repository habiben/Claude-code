"""Original demo alphabet (“ÅH Demo Grotesk”).

A geometric monoline sans constructed here from simple primitives
(stems, bars, rings, arcs, diagonals).  It is written out as ordinary SVG
files – with group transforms, circles, compound paths and even-odd
fills – and then imported through the very same pipeline as user files,
so the demo exercises the complete workflow.
"""
from __future__ import annotations

import io
import math
import zipfile

import pathops

from .outlines import ellipse_path, path_to_d, rect_path

CAP, XH, ASC, DESC = 700, 500, 735, -205
S = 94        # vertical stem
T = 82        # horizontal stroke
O = 12        # overshoot
DOT = 58      # dot radius


def U(*ps):
    out = pathops.Path()
    for p in ps:
        out = pathops.op(out, p, pathops.PathOp.UNION, fix_winding=True)
    return out


def D(a, b):
    return pathops.op(a, b, pathops.PathOp.DIFFERENCE, fix_winding=True)


def I(a, b):
    return pathops.op(a, b, pathops.PathOp.INTERSECTION, fix_winding=True)


def poly(*pts):
    p = pathops.Path()
    p.moveTo(*pts[0])
    for q in pts[1:]:
        p.lineTo(*q)
    p.close()
    return p


def box(x0, y0, x1, y1):
    return rect_path(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def stem(x, y0, y1, w=S):
    return box(x, y0, x + w, y1)


def bar(x0, x1, y, h=T):
    return box(x0, y, x1, y + h)


def ring(cx, cy, rx, ry, wx=S, wy=T):
    return D(ellipse_path(cx, cy, rx, ry), ellipse_path(cx, cy, rx - wx, ry - wy))


def diag(x0, y0, x1, y1, w=S * 1.08):
    """Diagonal stroke between two baseline/cap points with horizontal cuts."""
    ang = math.atan2(abs(x1 - x0), abs(y1 - y0))
    hw = w / math.cos(ang) / 2
    return poly((x0 - hw, y0), (x0 + hw, y0), (x1 + hw, y1), (x1 - hw, y1))


def dot(cx, cy, r=DOT):
    return ellipse_path(cx, cy, r, r)


def rot180(p, cx, cy):
    return p.transform(-1, 0, 0, -1, 2 * cx, 2 * cy)


def flipx(p, cx):
    return p.transform(-1, 0, 0, 1, 2 * cx, 0)


BIG = 5000


def keep_x(p, lo=-BIG, hi=BIG):
    return I(p, box(lo, -BIG, hi, BIG))


def keep_y(p, lo=-BIG, hi=BIG):
    return I(p, box(-BIG, lo, BIG, hi))


# ------------------------------------------------------------- lowercase parts
def o_ring(x, w=520, y0=-O, y1=XH + O):
    return ring(x + w / 2, (y0 + y1) / 2, w / 2, (y1 - y0) / 2)


def arch(x0, x1, top=XH + O, shoulder=XH * 0.45):
    """n-arch: upper half ring from x0 to x1 + right stem down to baseline."""
    r = (x1 - x0) / 2
    ry = top - shoulder
    a = keep_y(ring(x0 + r, shoulder, r, ry), shoulder)
    return U(a, stem(x1 - S, 0, shoulder + 1))


def make_s(width, height, stem_w, bar_h, over=O):
    """Geometric S from two stacked rings sharing the middle stroke."""
    top_y, bot_y = height + over, -over
    total = top_y - bot_y + bar_h
    ryb = total * 0.52 / 2
    ryt = total / 2 - ryb
    cb = bot_y + ryb
    ct = top_y - ryt
    cx = width / 2
    rxt, rxb = width / 2 - width * 0.04, width / 2
    rt = ring(cx, ct, rxt, ryt, stem_w, bar_h)
    rb = ring(cx, cb, rxb, ryb, stem_w, bar_h)
    top = U(keep_y(rt, ct), I(rt, box(-BIG, -BIG, cx, ct)))
    top = D(top, box(cx + rxt * 0.25, -BIG, BIG, ct + ryt * 0.18))
    bot = U(keep_y(rb, -BIG, cb), I(rb, box(cx, cb, BIG, BIG)))
    bot = D(bot, box(-BIG, cb - ryb * 0.18, cx - rxb * 0.25, BIG))
    return U(top, bot)


def lower():
    g = {}
    W = 520
    g["o"] = o_ring(0, W)
    g["b"] = U(stem(0, 0, ASC), o_ring(0, W))
    g["p"] = U(stem(0, DESC, XH), o_ring(0, W))
    g["d"] = U(stem(W - S, 0, ASC), o_ring(0, W))
    g["q"] = U(stem(W - S, DESC, XH), o_ring(0, W))
    g["a"] = U(stem(W - S, 0, XH), o_ring(0, W))
    hook = keep_y(ring(W / 2, -40, W / 2, 165 + O), -BIG, -40)
    hook = D(hook, box(-BIG, -40 - 165 * 0.45, W / 2, BIG))
    g["g"] = U(stem(W - S, -40, XH), o_ring(0, W), hook)
    c = D(o_ring(0, W), poly((W / 2, XH / 2), (W + 50, XH + 120), (W + 50, -120)))
    g["c"] = c
    e = U(D(o_ring(0, W), poly((W / 2, XH / 2 - 10), (W + 60, XH / 2 - 10), (W + 60, -60))),
          bar(30, W - 30, XH / 2 - T / 2 + 10))
    g["e"] = e
    g["n"] = U(stem(0, 0, XH), arch(0, 500))
    g["h"] = U(stem(0, 0, ASC), arch(0, 500))
    g["m"] = U(stem(0, 0, XH), arch(0, 420), arch(420 - S, 840 - S))
    g["u"] = rot180(g["n"], 250, XH / 2)
    g["r"] = U(stem(0, 0, XH), keep_x(keep_y(ring(250, XH * 0.45, 250, XH * 0.55 + O), XH * 0.45), -BIG, 300))
    g["i"] = U(stem(0, 0, XH), dot(S / 2, XH + 150))
    g["l"] = stem(0, 0, ASC)
    j_hook = keep_x(keep_y(ring(S / 2 - 90, -40, 90 + S / 2, 165 + O, S, T), -BIG, -40), -BIG, S)
    g["j"] = U(stem(0, -40, XH), j_hook, dot(S / 2, XH + 150))
    g["f"] = U(stem(60, 0, ASC - 140),
               keep_x(keep_y(ring(60 + 150, ASC - 150, 150, 150 + O), ASC - 150), -BIG, 60 + 150 + 40),
               bar(0, 330, XH - T))
    t_hook = D(keep_y(ring(60 + 160, 160, 160, 160 + O), -BIG, 160), box(60 + 160 + 60, 40, BIG, BIG))
    g["t"] = U(stem(60, 150, 650), keep_x(t_hook, 60, BIG), bar(0, 320, XH - T))
    g["k"] = U(stem(0, 0, ASC), diag(S, 200, 420, XH, S), diag(140, 250, 470, 0, S * 1.05))
    g["k"] = D(g["k"], box(470 + 60, -BIG, BIG, BIG))
    g["v"] = U(diag(30, XH, 260, 0), diag(490, XH, 260, 0))
    g["w"] = U(diag(30, XH, 210, 0), diag(390, XH, 210, 0), diag(390, XH, 570, 0), diag(750, XH, 570, 0))
    g["w"] = D(g["w"], box(-BIG, XH, BIG, BIG))
    g["v"] = keep_y(g["v"], 0, XH)
    g["x"] = keep_y(U(diag(40, XH, 460, 0), diag(460, XH, 40, 0)), 0, XH)
    g["y"] = keep_y(U(diag(30, XH, 260, 0), diag(490, XH, 150, DESC)), DESC, XH)
    g["z"] = U(bar(30, 440, XH - T), bar(20, 450, 0), diag(400, XH - T, 70, T, S))
    g["s"] = make_s(440, XH, S * 0.9, T * 0.92)
    return g


def upper():
    g = {}
    g["H"] = U(stem(0, 0, CAP), stem(560, 0, CAP), bar(0, 650, CAP / 2 - T / 2))
    g["I"] = stem(0, 0, CAP)
    g["E"] = U(stem(0, 0, CAP), bar(0, 480, CAP - T), bar(0, 450, CAP / 2 - T / 2), bar(0, 490, 0))
    g["F"] = U(stem(0, 0, CAP), bar(0, 480, CAP - T), bar(0, 440, CAP / 2 - T / 2 - 20))
    g["L"] = U(stem(0, 0, CAP), bar(0, 470, 0))
    g["T"] = U(bar(0, 600, CAP - T), stem(300 - S / 2, 0, CAP))
    W = 700
    g["O"] = ring(W / 2, CAP / 2, W / 2, CAP / 2 + O)
    g["Q"] = U(g["O"], diag(430, 170, 640, -60, S))
    g["Q"] = keep_y(g["Q"], -60 - 0, BIG)
    g["C"] = D(g["O"], poly((W / 2, CAP / 2), (W + 50, CAP + 160), (W + 50, -160)))
    G = D(g["O"], poly((W / 2, CAP / 2), (W + 50, CAP + 140), (W + 50, CAP / 2)))
    g["G"] = U(G, bar(380, W, CAP / 2 - T / 2 - 20), stem(W - S, 40, CAP / 2 - 20))
    g["D"] = U(stem(0, 0, CAP), bar(0, 300, 0), bar(0, 300, CAP - T),
               keep_x(ring(300, CAP / 2, 330, CAP / 2), 300))
    bowl_top = U(bar(0, 300, CAP - T), bar(0, 300, CAP / 2 - T / 2 + 10),
                 keep_x(ring(300, CAP * 0.735 + 2, 210, CAP * 0.265 - 2 + 0.5), 300))
    g["P"] = U(stem(0, 0, CAP), bowl_top)
    g["R"] = U(g["P"], diag(330, CAP / 2 - 20, 540, 0, S * 1.05))
    bowl_bot = U(bar(0, 330, 0), keep_x(ring(330, CAP * 0.26 + 4, 230, CAP * 0.26 + 4), 330))
    g["B"] = U(stem(0, 0, CAP), bowl_top, bowl_bot, bar(0, 330, CAP / 2 - T / 2 + 10))
    g["U"] = U(stem(0, 270, CAP), stem(620 - S, 270, CAP),
               keep_y(ring(310, 270, 310, 270 + O), -BIG, 270))
    g["J"] = U(stem(420 - S, 230, CAP), keep_y(ring(210, 230, 210, 230 + O), -BIG, 230))
    g["J"] = keep_x(g["J"], 0, BIG)
    g["J"] = D(g["J"], box(-BIG, 150, 90, BIG))
    g["V"] = keep_y(U(diag(30, CAP, 330, 0), diag(630, CAP, 330, 0)), 0, CAP)
    g["A"] = keep_y(U(diag(30, 0, 330, CAP), diag(630, 0, 330, CAP), bar(140, 520, 180)), 0, CAP)
    g["W"] = keep_y(U(diag(30, CAP, 240, 0), diag(470, CAP, 240, 0), diag(470, CAP, 700, 0),
                      diag(910, CAP, 700, 0)), 0, CAP)
    g["M"] = keep_y(U(stem(0, 0, CAP), stem(700, 0, CAP), diag(S / 2 + 10, CAP, 397, 110, S * 0.95),
                      diag(700 + S / 2 - 10, CAP, 397, 110, S * 0.95)), 0, CAP)
    g["N"] = keep_y(U(stem(0, 0, CAP), stem(560, 0, CAP), diag(S / 2 + 6, CAP, 560 + S / 2 - 6, 0, S)), 0, CAP)
    g["K"] = keep_y(U(stem(0, 0, CAP), diag(S, 250, 560, CAP, S), diag(180, 330, 570, 0, S * 1.05)), 0, CAP)
    g["K"] = D(g["K"], box(-BIG, -BIG, -1, BIG))
    g["X"] = keep_y(U(diag(40, CAP, 600, 0), diag(600, CAP, 40, 0)), 0, CAP)
    g["Y"] = keep_y(U(diag(30, CAP, 320, 330), diag(610, CAP, 320, 330), stem(320 - S / 2, 0, 340)), 0, CAP)
    g["Z"] = U(bar(30, 580, CAP - T), bar(20, 590, 0), diag(540, CAP - T, 80, T, S * 1.02))
    g["S"] = make_s(600, CAP, S, T)
    return g


def figures():
    g = {}
    W = 520
    g["0"] = ring(W / 2, CAP / 2, W / 2, CAP / 2 + O)
    g["1"] = U(stem(200, 0, CAP), diag(60, CAP - 180, 220, CAP, S * 0.9))
    g["1"] = keep_y(D(g["1"], box(-BIG, -BIG, 30, BIG)), 0, CAP)
    cx2, cy2, rx2, ry2 = W / 2, CAP * 0.71, W / 2 - 10, CAP * 0.29 + O
    r2 = ring(cx2, cy2, rx2, ry2)
    top = U(keep_y(r2, cy2), I(r2, box(cx2, cy2 - ry2 * 0.55, BIG, cy2)))
    top = D(top, box(-BIG, -BIG, cx2 - rx2 * 0.3, cy2 + ry2 * 0.2))
    a = math.radians(-38)
    sx, sy = cx2 + (rx2 - S / 2) * math.cos(a), cy2 + (ry2 - T / 2) * math.sin(a)
    g["2"] = keep_y(U(top, diag(sx, sy, S / 2 + 20, T / 2, S * 1.02), bar(20, W, 0)), 0, BIG)
    up = keep_x(ring(W / 2 - 20, CAP * 0.74, W / 2 - 30, CAP * 0.26 + O - 4), W / 2 - 20)
    lo = keep_x(ring(W / 2 - 20, CAP * 0.27, W / 2, CAP * 0.27 + O), W / 2 - 20)
    g["3"] = U(up, lo, bar(40, W / 2 - 10, CAP - T + O), bar(150, W / 2, CAP / 2 - T / 2 + 10),
               bar(20, W / 2, -O))
    g["4"] = U(keep_y(diag(350 + S * 0.45, CAP, 40, 190 + T / 2, S), 190, CAP), bar(20, W, 190), stem(350, 0, CAP))
    g["4"] = D(g["4"], box(-BIG, -BIG, 10, BIG))
    lo5 = keep_x(ring(W / 2 - 10, CAP * 0.3, W / 2 - 10, CAP * 0.3 + O), W / 2 - 10)
    g["5"] = U(bar(60, W - 20, CAP - T), stem(60, CAP * 0.45, CAP), lo5,
               bar(60, W / 2, CAP * 0.6 - T + O), bar(0, W / 2, -O))
    six = ring(W / 2, CAP * 0.3, W / 2, CAP * 0.3 + O)
    a6 = math.radians(160)
    sx6, sy6 = W / 2 + (W / 2 - S / 2) * math.cos(a6), CAP * 0.3 + (CAP * 0.3 + O - T / 2) * math.sin(a6)
    g["6"] = U(six, keep_y(diag(sx6, sy6, W * 0.62, CAP, S * 1.05), CAP * 0.3, CAP))
    g["9"] = rot180(g["6"], W / 2, CAP / 2)
    g["7"] = U(bar(20, W, CAP - T), D(diag(W - 50, CAP - T, 150, 0, S * 1.05), box(-BIG, CAP - T, BIG, BIG)))
    g["7"] = keep_y(g["7"], 0, CAP)
    g["8"] = U(ring(W / 2, CAP * 0.74, W / 2 - 40, CAP * 0.26 + O, S * 0.95, T),
               ring(W / 2, CAP * 0.27, W / 2, CAP * 0.27 + O, S, T))
    return g


def punctuation():
    g = {}
    g["."] = dot(DOT, DOT - O + 4)
    comma = U(dot(DOT, DOT - O + 4), poly((DOT * 2 - 2, DOT), (DOT * 2 - 30, -150), (10, -150), (40, DOT)))
    g[","] = comma
    g[":"] = U(dot(DOT, DOT - O + 4), dot(DOT, XH - DOT + O - 4))
    g[";"] = U(comma, dot(DOT, XH - DOT + O - 4))
    g["!"] = U(dot(DOT, DOT - O + 4), poly((DOT - S / 2, CAP), (DOT + S / 2, CAP), (DOT + S / 2 - 12, 190), (DOT - S / 2 + 12, 190)))
    qc, qy, qrx, qry = 230, CAP * 0.73, 230, CAP * 0.27 + O
    rq = ring(qc, qy, qrx, qry)
    q = U(keep_y(rq, qy), I(rq, box(qc - S / 2, -BIG, BIG, qy)))
    q = D(q, box(-BIG, -BIG, qc - qrx * 0.3, qy + qry * 0.2))
    g["?"] = U(q, stem(qc - S / 2, 200, qy - qry + T), dot(qc, DOT - O + 4))
    g["-"] = bar(0, 300, 245)
    g["–"] = bar(0, 500, 245)
    g["—"] = bar(0, 1000, 245)
    g["'"] = box(0, CAP - 220, S - 10, CAP)
    g["\""] = U(box(0, CAP - 220, S - 10, CAP), box(170, CAP - 220, 170 + S - 10, CAP))
    quote = U(dot(DOT, CAP - DOT), poly((DOT * 2 - 2, CAP - DOT), (DOT * 2 - 30, CAP - 300), (10, CAP - 300), (40, CAP - DOT)))
    g["’"] = quote
    g["‘"] = rot180(quote, DOT, CAP - 150 - 10)
    g["”"] = U(quote, quote.transform(1, 0, 0, 1, 170, 0))
    g["“"] = rot180(g["”"], DOT + 85, CAP - 160)
    paren = keep_x(ring(300, CAP / 2 - 40, 300, CAP / 2 + 150, S * 0.9, T), -BIG, 160)
    g["("] = paren
    g[")"] = flipx(paren, 80)
    g["/"] = keep_y(diag(40, -140, 360, CAP + 40, S * 0.95), -140, CAP + 40)
    g["+"] = U(bar(0, 440, 280), stem(220 - S / 2, 110, 450 + T - 10))
    g["="] = U(bar(0, 440, 380), bar(0, 440, 180))
    return g


def accents(g):
    up, lo = g, g
    ring_c = ring(0, 0, 105, 105, 64, 64)
    d2 = lambda cx, y: U(dot(cx - 110, y), dot(cx + 110, y))  # noqa: E731
    acute = diag(0, 0, 120, 160, S * 0.9)
    out = {}
    out["Å"] = U(up["A"], ring_c.transform(1, 0, 0, 1, 330, CAP + 150))
    out["Ä"] = U(up["A"], d2(330, CAP + 120))
    out["Ö"] = U(up["O"], d2(350, CAP + 120 + O))
    out["Ü"] = U(up["U"], d2(310, CAP + 120))
    out["É"] = U(up["E"], acute.transform(1, 0, 0, 1, 200, CAP + 60))
    out["Ø"] = U(up["O"], keep_y(diag(60, -40, 640, CAP + 40, S * 0.9), -40, CAP + 40))
    out["Æ"] = U(keep_y(U(diag(30, 0, 420, CAP, S * 1.08), bar(160, 470, 180)), 0, CAP),
                 stem(420, 0, CAP), bar(420, 860, CAP - T), bar(420, 830, CAP / 2 - T / 2), bar(420, 870, 0))
    out["å"] = U(lo["a"], ring_c.transform(0.92, 0, 0, 0.92, 260, XH + 170))
    out["ä"] = U(lo["a"], d2(260, XH + 150))
    out["ö"] = U(lo["o"], d2(260, XH + 150))
    out["ü"] = U(lo["u"], d2(250, XH + 150))
    out["é"] = U(lo["e"], acute.transform(1, 0, 0, 1, 210, XH + 70))
    out["ø"] = U(lo["o"], keep_y(diag(40, -50, 480, XH + 50, S * 0.85), -50, XH + 50))
    ae = U(D(lo["a"], box(400, -BIG, BIG, BIG)), stem(400 - S, 0, XH),
           lo["e"].transform(1, 0, 0, 1, 400 - S - 20, 0))
    out["æ"] = ae
    return out


def build_glyphs():
    g = {}
    g.update(upper())
    g.update(lower())
    g.update(figures())
    g.update(punctuation())
    g.update(accents(g))
    return g


FILE_NAMES = {".": "period", ",": "comma", ":": "colon", ";": "semicolon", "!": "exclam", "?": "question",
              "-": "hyphen", "–": "endash", "—": "emdash", "'": "quotesingle", "\"": "quotedbl",
              "’": "quoteright", "‘": "quoteleft", "”": "quotedblright", "“": "quotedblleft",
              "(": "parenleft", ")": "parenright", "/": "slash", "+": "plus", "=": "equal"}


def file_name(ch):
    if ch in FILE_NAMES:
        return FILE_NAMES[ch]
    if ch.isupper():
        return "%s" % ch if ord(ch) < 128 else "uni%04X" % ord(ch)
    if ord(ch) >= 128:
        return "uni%04X" % ord(ch)
    return ch


ARTBOARD_H = 1000
BASELINE = 780


def glyph_svg(ch, path, variant=0):
    """Emit an artboard SVG (shared 1000-high artboard, baseline at 780)."""
    b = path.bounds
    pad = 40
    w = int(b[2] - b[0] + pad * 2)
    # y-down svg coordinates: flip around the baseline via a group transform
    tx = pad - b[0]
    d = path_to_d(path)
    if ch in "oO0.":
        body = f'<path fill-rule="evenodd" d="{d}"/>'
    else:
        body = f'<path d="{d}"/>'
    if variant % 3 == 1:
        # exercise nested transforms
        inner = f'<g transform="translate({tx / 2:.2f} 0)">{body}</g>'
        g = f'<g transform="matrix(1 0 0 -1 {tx / 2:.2f} {BASELINE})">{inner}</g>'
    else:
        g = f'<g transform="translate({tx:.2f} {BASELINE}) scale(1 -1)">{body}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{ARTBOARD_H}" '
            f'viewBox="0 0 {w} {ARTBOARD_H}"><title>{ch}</title><g fill="#111">{g}</g></svg>')


def demo_files():
    """Return [(filename, bytes)] – one SVG per glyph, as a designer would export."""
    files = []
    for i, (ch, p) in enumerate(sorted(build_glyphs().items())):
        files.append((f"{file_name(ch)}.svg", glyph_svg(ch, p, i).encode("utf-8")))
    return files


def demo_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in demo_files():
            z.writestr("demo-grotesk/" + name, data)
    return buf.getvalue()


def demo_sheet() -> bytes:
    """All glyphs in one SVG, one named group per glyph, laid out in rows."""
    glyphs = sorted(build_glyphs().items())
    parts = []
    x, row = 40, 0
    for ch, p in glyphs:
        b = p.bounds
        w = b[2] - b[0]
        if x + w > 6000:
            x, row = 40, row + 1
        base = 900 + row * 1200
        gid = file_name(ch)
        parts.append(f'<g id="{gid}" transform="translate({x - b[0]:.1f} {base}) scale(1 -1)">'
                     f'<path d="{path_to_d(p)}"/></g>')
        x += w + 120
    h = 900 + (row + 1) * 1200
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 6200 {h}">' + "".join(parts) + "</svg>").encode()
