"""Shop-sign lettering: a single-stroke capital alphabet drawn for this project, and text layout.

The letters are defined here as lines and arcs (no font file is used or shipped). `write()` puts them in
data/out/lettering.json; the viewer turns that into a distance-field texture when it starts. The exporter
uses `layout()` to place one quad per letter on a shop's fascia.
Units: the height of a capital is 1; x runs right, y runs up from the baseline.
"""
from __future__ import annotations

import json
import math
import os
import unicodedata

GRID = 8            # the texture holds GRID x GRID letters
CELL = 1.4          # a letter's cell, in capital heights
ORIGIN = 0.2        # the baseline and the left edge of a letter sit this far inside its cell
HALF = 0.065        # half the stroke width
SPACING = 0.17      # between letters
SPACE = 0.36        # width of a blank


def L(*p):
    return [[p[i], p[i + 1]] for i in range(0, len(p), 2)]


def A(cx, cy, rx, ry, a0, a1):
    n = max(4, int(abs(a1 - a0) / 15))
    return [[round(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), 4),
             round(cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)), 4)] for i in range(n + 1)]


DOT = L(.04, 0, .04, .02)
P_BOWL = L(0, 1, .3, 1) + A(.3, .73, .28, .27, 90, -90) + L(.3, .46, 0, .46)
O_RING = A(.39, .5, .39, .5, 0, 360)
FONT = {
    "A": (.70, [L(0, 0, .35, 1, .70, 0), L(.14, .36, .56, .36)]),
    "B": (.60, [L(0, 0, 0, 1), L(0, 1, .28, 1) + A(.28, .76, .26, .24, 90, -90) + L(.28, .52, 0, .52),
                L(.28, .52, .32, .52) + A(.32, .26, .28, .26, 90, -90) + L(.32, 0, 0, 0)]),
    "C": (.70, [A(.39, .5, .39, .5, 50, 310)]),
    "D": (.68, [L(0, 0, 0, 1), L(0, 1, .22, 1) + A(.22, .5, .46, .5, 90, -90) + L(.22, 0, 0, 0)]),
    "E": (.54, [L(.54, 1, 0, 1, 0, 0, .54, 0), L(0, .52, .44, .52)]),
    "F": (.52, [L(.52, 1, 0, 1, 0, 0), L(0, .52, .42, .52)]),
    "G": (.78, [A(.39, .5, .39, .5, 50, 360) + L(.78, .5, .46, .5)]),
    "H": (.66, [L(0, 0, 0, 1), L(.66, 0, .66, 1), L(0, .52, .66, .52)]),
    "I": (.08, [L(.04, 0, .04, 1)]),
    "J": (.44, [L(.44, 1, .44, .24) + A(.22, .24, .22, .24, 0, -180)]),
    "K": (.62, [L(0, 0, 0, 1), L(.60, 1, 0, .40), L(.20, .59, .62, 0)]),
    "L": (.50, [L(0, 1, 0, 0, .50, 0)]),
    "M": (.82, [L(0, 0, 0, 1, .41, .28, .82, 1, .82, 0)]),
    "N": (.68, [L(0, 0, 0, 1, .68, 0, .68, 1)]),
    "O": (.78, [O_RING]),
    "P": (.58, [L(0, 0, 0, 1), P_BOWL]),
    "Q": (.78, [O_RING, L(.50, .24, .80, -.06)]),
    "R": (.60, [L(0, 0, 0, 1), P_BOWL, L(.30, .46, .60, 0)]),
    "S": (.58, [A(.29, .75, .27, .25, 35, 270) + A(.29, .25, .29, .25, 90, -145)]),
    "T": (.62, [L(0, 1, .62, 1), L(.31, 1, .31, 0)]),
    "U": (.66, [L(0, 1, 0, .33) + A(.33, .33, .33, .33, 180, 360) + L(.66, .33, .66, 1)]),
    "V": (.68, [L(0, 1, .34, 0, .68, 1)]),
    "W": (.96, [L(0, 1, .24, 0, .48, .74, .72, 0, .96, 1)]),
    "X": (.64, [L(0, 0, .64, 1), L(0, 1, .64, 0)]),
    "Y": (.64, [L(0, 1, .32, .48, .64, 1), L(.32, .48, .32, 0)]),
    "Z": (.60, [L(0, 1, .60, 1, 0, 0, .60, 0)]),
    "0": (.56, [A(.28, .5, .28, .5, 0, 360)]),
    "1": (.30, [L(0, .78, .30, 1, .30, 0)]),
    "2": (.56, [A(.28, .72, .28, .28, 160, -40) + L(0, 0, .56, 0)]),
    "3": (.54, [A(.26, .74, .26, .26, 150, -90) + A(.26, .25, .28, .25, 90, -150)]),
    "4": (.60, [L(.46, 0, .46, 1, 0, .30, .60, .30)]),
    "5": (.56, [L(.50, 1, .06, 1, .03, .56) + A(.27, .30, .29, .30, 115, -150)]),
    "6": (.56, [A(.28, .30, .28, .30, 0, 360), L(.40, 1, .05, .46)]),
    "7": (.56, [L(0, 1, .56, 1, .18, 0)]),
    "8": (.56, [A(.28, .75, .24, .25, 0, 360), A(.28, .26, .28, .26, 0, 360)]),
    "9": (.56, [A(.28, .70, .28, .30, 0, 360), L(.51, .54, .16, 0)]),
    "&": (.70, [L(.68, 0, .18, .68, .20, .88, .34, 1, .48, .88, .46, .70, .06, .30, .08, .10, .26, 0, .44, .06, .68, .42)]),
    "'": (.08, [L(.04, 1, .04, .76)]),
    "-": (.36, [L(0, .42, .36, .42)]),
    ".": (.08, [DOT]),
    ",": (.08, [L(.05, .02, .01, -.12)]),
    ":": (.08, [DOT, L(.04, .50, .04, .52)]),
    "!": (.08, [L(.04, 1, .04, .30), DOT]),
    "+": (.50, [L(0, .42, .50, .42), L(.25, .17, .25, .67)]),
    "/": (.40, [L(0, 0, .40, 1)]),
}
ORDER = list(FONT)
SAME = {"’": "'", "‘": "'", "`": "'", "–": "-", "—": "-", "·": "-", "•": "-", "|": "-", "@": "A", "Œ": "OE", "Æ": "AE", "ß": "SS"}


def clean(text: str) -> str:
    """Capitals without accents, as on a painted fascia; anything the alphabet lacks becomes a blank."""
    t = "".join(SAME.get(c, c) for c in text.upper())
    t = "".join(c for c in unicodedata.normalize("NFD", t) if not unicodedata.combining(c))
    return " ".join("".join(c if c in FONT else " " for c in t).split())


def width(text: str) -> float:
    return sum(SPACE if c == " " else FONT[c][0] for c in text) + SPACING * max(len(text) - 1, 0)


def layout(text: str):
    """[(letter index, x of its left edge)] for a cleaned text starting at x = 0."""
    out, x = [], 0.0
    for c in text:
        if c != " ":
            out.append((ORDER.index(c), x))
        x += (SPACE if c == " " else FONT[c][0]) + SPACING
    return out


def alphabet():
    """The sheet can use the same letters without an area or any of the geodata dependencies."""
    assert len(ORDER) <= GRID * GRID
    return {"grid": GRID, "cell": CELL, "origin": ORIGIN, "half": HALF,
            "glyphs": [{"c": c, "w": FONT[c][0], "strokes": FONT[c][1]} for c in ORDER]}


def write():
    from .common import OUT
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "lettering.json"
    text = json.dumps(alphabet())
    if not path.exists() or path.read_text() != text:     # moved into place, not written over: a map holds it as a hard link (compose.py)
        tmp = path.with_name(f"lettering.{os.getpid()}.tmp")
        tmp.write_text(text)
        os.replace(tmp, path)
    return path


if __name__ == "__main__":
    print(write(), len(ORDER), "letters;", clean("L'Épicerie – Café & Cie n°5"), round(width(clean("Café")), 2))
