"""Map file / group names to Unicode code points and glyph names."""
from __future__ import annotations

import re
import unicodedata

from fontTools import agl

# Target character set for the first release: Latin + Nordic.
BASIC = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    "abcdefghijklmnopqrstuvwxyz"
    "0123456789"
)
NORDIC = "ÅÄÖÆØÜÉåäöæøüé"
PUNCT = ".,:;!?¡¿'\"‘’“”‚„«»‹›-–—()[]{}/\\|&@#%*+=<>_~^`´¨°§¶•…·"
SYMBOLS = "$€£¥¢©®™"

CHARSET_GROUPS = [
    ("Uppercase", "ABCDEFGHIJKLMNOPQRSTUVWXYZ"),
    ("Lowercase", "abcdefghijklmnopqrstuvwxyz"),
    ("Nordic", NORDIC),
    ("Figures", "0123456789"),
    ("Punctuation", PUNCT),
    ("Symbols", SYMBOLS),
]
ESSENTIAL = set(BASIC + "ÅÄÖåäö.,:;!?'\"-()&")

WORDS = {
    # friendly words designers commonly use for file names
    "space": 0x20, "dot": 0x2E, "fullstop": 0x2E, "stop": 0x2E, "punkt": 0x2E,
    "komma": 0x2C, "colon": 0x3A, "kolon": 0x3A, "semikolon": 0x3B,
    "exclamation": 0x21, "excl": 0x21, "utropstecken": 0x21, "question": 0x3F, "frageteken": 0x3F,
    "fragetecken": 0x3F, "apostrophe": 0x27, "quote": 0x22, "dash": 0x2013, "endash": 0x2013,
    "emdash": 0x2014, "hyphen": 0x2D, "bindestreck": 0x2D, "minus": 0x2212, "plus": 0x2B, "equal": 0x3D,
    "equals": 0x3D, "at": 0x40, "hash": 0x23, "number": 0x23, "and": 0x26, "ampersand": 0x26,
    "slash": 0x2F, "backslash": 0x5C, "percent": 0x25, "star": 0x2A, "asterisk": 0x2A,
    "parenleft": 0x28, "parenright": 0x29, "lparen": 0x28, "rparen": 0x29,
    "euro": 0x20AC, "dollar": 0x24, "pound": 0xA3, "sterling": 0xA3,
    "aring": None, "Aring": None,  # resolved by AGL (case sensitive)
}
CASE_HINTS_UPPER = re.compile(r"(?:^|[-_ .])(upper|uppercase|uc|cap|caps|versal|stor)(?:$|[-_ .])", re.I)
CASE_HINTS_LOWER = re.compile(r"(?:^|[-_ .])(lower|lowercase|lc|small|gemen|liten)(?:$|[-_ .])", re.I)
GENERIC = re.compile(r"^(?:frame|group|grupp|layer|lager|artboard|rityta|zeichenfläche|rectangle|rect|vector|vektor|"
                     r"ellipse|path|compound path|union|subtract|intersect|exclude|component|instance|slice|"
                     r"shape|image|bild|copy|kopia|untitled|namnlös)[\s_-]*\d*(?:[\s_-]*copy)?(?:[\s_-]*\d+)?$", re.I)
STRIP_PREFIX = re.compile(r"^(?:glyph|char|character|letter|tecken|bokstav|figure|siffra)[-_ ]+", re.I)


def glyph_name_for(cp: int) -> str:
    n = agl.UV2AGL.get(cp)
    if n:
        return n
    return "uni%04X" % cp if cp <= 0xFFFF else "u%05X" % cp


def char_label(cp: int | None) -> str:
    if cp is None:
        return "—"
    try:
        return chr(cp)
    except ValueError:
        return "?"


def _agl_lookup(token: str):
    if not token:
        return None
    try:
        s = agl.toUnicode(token)
    except Exception:
        s = ""
    if len(s) == 1:
        return ord(s)
    return None


def _from_code(token: str):
    m = re.fullmatch(r"(?:uni|u\+?|U\+?|0x)([0-9A-Fa-f]{4,6})", token)
    if m:
        cp = int(m.group(1), 16)
        if 0x20 <= cp <= 0x10FFFF:
            return cp
    return None


def map_name(name: str):
    """Return dict(codepoint, confidence, reason).

    confidence: 'exact' (unambiguous convention), 'likely' (heuristic) or
    'none' (no mapping).
    """
    raw = unicodedata.normalize("NFC", (name or "").strip())
    if not raw:
        return {"codepoint": None, "confidence": "none", "reason": "No name"}
    # single character file names: "A", "å", "?"
    if len(raw) == 1:
        return {"codepoint": ord(raw), "confidence": "exact", "reason": "Single character name"}
    cp = _from_code(raw)
    if cp is not None:
        return {"codepoint": cp, "confidence": "exact", "reason": "Unicode code in name"}
    # UFO convention: uppercase letters followed by underscore, e.g. "A_" or "A_ring"
    m = re.fullmatch(r"([A-Z])_", raw)
    if m:
        return {"codepoint": ord(m.group(1)), "confidence": "exact", "reason": "UFO-style uppercase name"}
    cp = _agl_lookup(raw)
    if cp is not None:
        return {"codepoint": cp, "confidence": "exact", "reason": "Glyph name"}
    if raw.lower() in WORDS and WORDS[raw.lower()]:
        return {"codepoint": WORDS[raw.lower()], "confidence": "likely", "reason": "Descriptive name"}

    if GENERIC.match(raw):
        return {"codepoint": None, "confidence": "none", "reason": "Generic layer name (e.g. “Frame 7”)"}
    # Tokenised heuristics: "A-uppercase", "lc_a", "glyph-A", "A copy", "Frame 3 / A"
    base = STRIP_PREFIX.sub("", raw)
    upper_hint = bool(CASE_HINTS_UPPER.search(raw))
    lower_hint = bool(CASE_HINTS_LOWER.search(raw))
    tokens = [t for t in re.split(r"[\s_\-./|,]+", base) if t]
    tokens = [t for t in tokens if not CASE_HINTS_UPPER.fullmatch(t) and not CASE_HINTS_LOWER.fullmatch(t)]
    tokens = [t for t in tokens if t.lower() not in ("copy", "kopia", "final", "v1", "v2", "outlined", "outline")]
    for t in tokens:
        cp = _from_code(t)
        if cp is not None:
            return {"codepoint": cp, "confidence": "likely", "reason": "Unicode code in name"}
    singles = [t for t in tokens if len(t) == 1]
    if len(singles) == 1:
        ch = singles[0]
        if ch.isalpha() and (upper_hint or lower_hint):
            ch = ch.upper() if upper_hint else ch.lower()
        return {"codepoint": ord(ch), "confidence": "likely", "reason": "Character found in name"}
    for t in tokens:
        cp = _agl_lookup(t)
        if cp is not None:
            return {"codepoint": cp, "confidence": "likely", "reason": "Glyph name found in name"}
        if t.lower() in WORDS and WORDS[t.lower()]:
            return {"codepoint": WORDS[t.lower()], "confidence": "likely", "reason": "Descriptive name"}
    return {"codepoint": None, "confidence": "none", "reason": "Name not recognised"}


def base_letter(cp: int) -> int | None:
    """Base letter of a precomposed character (Å → A); None if not decomposable."""
    d = unicodedata.decomposition(chr(cp))
    if not d or d.startswith("<"):
        special = {"Ø": "O", "ø": "o", "Æ": None, "æ": None}
        b = special.get(chr(cp))
        return ord(b) if b else None
    first = int(d.split()[0], 16)
    return first


def category(cp: int | None) -> str:
    """Broad design category used by placement, spacing and kerning."""
    if cp is None:
        return "other"
    ch = chr(cp)
    cat = unicodedata.category(ch)
    if cat == "Lu" or ch in "ÆØ":
        return "upper"
    if cat == "Ll":
        return "lower"
    if cat == "Nd":
        return "figure"
    if cat.startswith("P"):
        return "punct"
    if cat.startswith("S"):
        return "symbol"
    if cat.startswith("Z"):
        return "space"
    return "other"


# Reference letters for metric inference
FLAT_BOTTOM = set("HIEFKLMNTXZhiklmnrxz1247")
FLAT_TOP_CAPS = set("HIEFTZ")
FLAT_TOP_X = set("xzvwyu")
ASCENDERS = set("bdhkl")
DESCENDERS_FLAT = set("pq")
LOWER_ASC = set("bdfhklt")  # reach ascender (t is shorter; treated as ascender-ish)
LOWER_DESC = set("gjpqy")
