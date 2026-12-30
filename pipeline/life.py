"""Street life: the walkers and seated figures, the cars, the bus and the train.

Every model is a plain stand-in drawn with the same few shapes and paints as the parked cars (streetlife.py): a
figure is a lay figure with a pale head and no face, a bus and a coach carry no livery. Each stands at the origin
of its own frame, facing +x, its feet, wheels or seat at z = 0; the viewer sets it down and turns it.

They move on a network drawn from OpenStreetMap (`net`, below): cars, cyclists and buses on a lane to the right of each
street's axis, the way the street runs; walkers on the pavements and crossings as they are mapped. How many, and when, comes
from the City's counts (busyness.py). What is by rule and not surveyed: a bus line is the streets between the stops that
carry its number, joined the short way round, not the line's real course; nothing obeys a traffic light.

  AREA=<name> uv run python -m pipeline.life            # the step: out/life/*.glb, models.json, net.json, stats.json
  AREA=<name> uv run python -m pipeline.life models     # the models only
"""
from __future__ import annotations

import json
import sys

import numpy as np

from .common import OUT
from .streetlife import CAR, DARK, _disc, _plate, add_bicycle

DIR = OUT / "life"
PALE, GLASS, WOOD, GREEN, RED, YELLOW, METAL = 120, 64, 80, 103, 160, 111, 40   # COLOR_0 alpha: the paints of look.ts
HEAD, TAIL = 133, 176     # the glass of a head lamp and of a tail lamp: pale and red by day, lit at night (look.ts lights these two paints)
O, U = np.zeros(2), np.array([1.0, 0.0])


# ---------------------------------------------------------------- shapes

def spindle(m, at, prof, col, sides=8):
    """A turned shape about a vertical axis at `at` (x, y): `prof` is [(z, radius), ...] from the foot up."""
    prof = np.asarray(prof, float)
    a = np.arange(sides) / sides * 2 * np.pi + np.pi / sides
    ca, sa = np.cos(a), np.sin(a)
    pos = np.concatenate([np.column_stack([at[0] + r * ca, at[1] + r * sa, np.full(sides, z)]) for z, r in prof])
    nrm = np.tile(np.column_stack([ca, sa, np.zeros(sides)]), (len(prof), 1))
    i = np.arange(sides); j = (i + 1) % sides
    tri = np.concatenate([np.column_stack([k * sides + i, k * sides + j, (k + 1) * sides + j, k * sides + i, (k + 1) * sides + j, (k + 1) * sides + i]).ravel()
                          for k in range(len(prof) - 1)])
    m.add(pos, nrm, col, np.zeros((len(pos), 2)), (0, 0), tri)
    for k, sgn in ((0, -1.0), (len(prof) - 1, 1.0)):          # the foot and the top, where they are not a point
        if prof[k, 1] > 1e-3:
            ring = pos[k * sides:(k + 1) * sides]
            fan = np.column_stack([np.zeros(sides - 2, int), np.arange(1, sides - 1), np.arange(2, sides)])
            m.add(ring, (0, 0, sgn), col, np.zeros((sides, 2)), (0, 0), (fan if sgn > 0 else fan[:, ::-1]).ravel())


def limb(m, p0, p1, r0, r1, col, sides=6):
    """A tapered rod from p0 to p1 (x, y, z), closed at both ends."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float)
    w = p1 - p0
    w = w / np.linalg.norm(w)
    e = np.cross(w, (0.0, 0.0, 1.0) if abs(w[2]) < 0.9 else (1.0, 0.0, 0.0))
    e = e / np.linalg.norm(e)
    f = np.cross(w, e)
    a = np.arange(sides) / sides * 2 * np.pi
    d = np.cos(a)[:, None] * e + np.sin(a)[:, None] * f
    pos = np.concatenate([p0 + r0 * d, p1 + r1 * d])
    i = np.arange(sides); j = (i + 1) % sides
    m.add(pos, np.concatenate([d, d]), col, np.zeros((2 * sides, 2)), (0, 0), np.column_stack([i, j, j + sides, i, j + sides, i + sides]).ravel())
    fan = np.column_stack([np.zeros(sides - 2, int), np.arange(1, sides - 1), np.arange(2, sides)])
    m.add(pos[:sides], -w, col, np.zeros((sides, 2)), (0, 0), fan[:, ::-1].ravel())
    m.add(pos[sides:], w, col, np.zeros((sides, 2)), (0, 0), fan.ravel())


def rect(s0, s1, h0, h1):
    return [(s0, h0), (s1, h0), (s1, h1), (s0, h1)]


# ---------------------------------------------------------------- walkers

CLOTH = 196                       # COLOR_0 alpha: clothing, one of twelve paints by the hash (look.ts, clothPaint)
STEP = ("1", "p", "2", "q")       # a step in four pictures: left foot forward, the right leg passing, right foot forward, the left passing


def head(m, s, hsh, z, hx, hair):
    pale = (6, *hsh, PALE)
    spindle(m, (hx, 0.0), [[z, 0.042 * s], [z + 0.03 * s, 0.064 * s], [z + 0.078 * s, 0.072 * s], [z + 0.122 * s, 0.054 * s], [z + 0.147 * s, 0.0]], pale)
    style, tone = hair
    hc = (6, *hsh, tone)
    if style in ("short", "long"):                           # hair: a cap set back on the head, so that the face stays bare
        spindle(m, (hx - 0.016 * s, 0.0), [[z + 0.062 * s, 0.071 * s], [z + 0.085 * s, 0.078 * s], [z + 0.126 * s, 0.060 * s], [z + 0.155 * s, 0.0]], hc)
        if style == "long":
            spindle(m, (hx - 0.036 * s, 0.0), [[z - 0.045 * s, 0.050 * s], [z + 0.02 * s, 0.066 * s], [z + 0.07 * s, 0.066 * s]], hc)
    elif style == "hat":                                     # a brim and a crown
        spindle(m, (hx, 0.0), [[z + 0.096 * s, 0.110 * s], [z + 0.106 * s, 0.110 * s], [z + 0.108 * s, 0.070 * s], [z + 0.165 * s, 0.064 * s], [z + 0.170 * s, 0.0]], hc)
    elif style == "beret":
        spindle(m, (hx - 0.012 * s, 0.01 * s), [[z + 0.098 * s, 0.070 * s], [z + 0.118 * s, 0.092 * s], [z + 0.140 * s, 0.080 * s], [z + 0.152 * s, 0.0]], hc)


def seated(m, i):
    """The chair top is z=0. Fold the legs below it, so the very same figure can sit on a stool.
    0..7 light clothes, 8..15 coats and scarves. The last two of each eight lean over the side table."""
    pose = i % 8
    cold = i >= 8
    tall, build = (1, .95, 1.07, .97, 1.03, .92, 1.02, .98)[pose], (.95, 1, 1.1, .88)[i % 4]
    lean = (.02, -.09, .12, .01, -.06, .04, .11, .13)[pose]
    hsh = ((i * 5 + i // 8) % 12, 31 + i)
    coat, leg = (6, *hsh, CLOTH), (6, *hsh, (DARK, GLASS, WOOD)[i % 3])
    shoe, pale = (6, *hsh, DARK), (6, *hsh, PALE)
    for side in (-1, 1):
        hip = [.01, side * .086, .085]
        knee, ankle = [.385, side * .10, .055], [.36 + .052 * side, side * .105, -.37]
        if pose in (3, 4) and side == 1:          # one knee over the other
            knee, ankle = [.385, -.049, .20], [.475, -.13, -.20]
        limb(m, hip, knee, .10, .072, leg)
        limb(m, knee, ankle, .072, .047, leg)
        spindle(m, knee[:2], [(knee[2] + z, r) for z, r in [(-.065, .04), (0, .076), (.068, .04)]], leg, 6)
        limb(m, np.add(ankle, [-.045, 0, -.025]), np.add(ankle, [.145, 0, -.04]), .056, .043, shoe, 5)

    # Move the rings of the jacket progressively forward with the shoulders.
    start = len(m.pos)
    width = build * (1.09 if cold else 1)
    spindle(m, (0, 0), [(z * tall, r * width) for z, r in
                        [(.045, .15), (.18, .166), (.31, .135), (.50, .175), (.57, .155), (.625, .072)]], coat)
    for ring in m.pos[start:]:
        ring[:, 0] += lean * (ring[:, 2] - .12) / .44
    if cold:
        scarf = (6, (i + 2) % 12, hsh[1], CLOTH)
        spindle(m, (lean, 0), [(.54 * tall, .135), (.61 * tall, .134), (.65 * tall, .102)], scarf)
        limb(m, [lean + .105, .055, .59 * tall], [lean + .15, .09, .36 * tall], .045, .05, scarf)
    hair = ("short", "long", "beret", "short", "hat", "long", "short", "beret")[pose]
    head(m, 1.64 * tall, hsh, .61 * tall, lean + .034, (hair, (DARK, WOOD, RED, YELLOW)[i % 4]))
    for side in (-1, 1):
        shoulder = [lean, side * .147 * width, .522 * tall]
        elbow, wrist, hand = [.087, side * .202, .266], [.277, side * .109, .18], [.345, side * .08, .162]
        if pose in (3, 4):
            elbow, wrist, hand = [.058, side * .194, .285], [.265, side * .06, .29], [.33, side * .035, .29]
        if pose in (6, 7) and side == (1 if pose == 6 else -1):
            elbow, wrist, hand = [.14, side * .31, .36], [.31, side * .385, .35], [.34, side * .443, .34]
        if pose == 5 and side == -1:             # a cup in one hand
            elbow, wrist, hand = [.11, -.20, .29], [.285, -.098, .46], [.28, -.057, .49]
            spindle(m, (.275, .014), [(.446, .035), (.536, .048)], pale)
        limb(m, shoulder, elbow, .07 * width, .054, coat)
        limb(m, elbow, wrist, .054, .038, coat)
        limb(m, wrist, hand, .038, .034, pale, 5)


def walker(m, tall=1.72, hsh=(0, 0), pose="1", coat="jacket", legs=DARK, build=1.0, hair=("short", DARK), carries=None):
    """A lay figure caught in a step (`pose`, one of STEP, or "0" standing). Its head is pale and has no face; it has
    hair or a hat, a coat in one of the clothing paints (by `hsh`), and may carry a bag, a pack, a tote or an umbrella."""
    s, b = tall, build
    paint, pale, leg, dark = (6, *hsh, CLOTH), (6, *hsh, PALE), (6, *hsh, legs), (6, *hsh, DARK)
    stride = {"1": 1, "2": -1}.get(pose, 0)
    swing_leg = {"p": -1, "q": 1}.get(pose, 0)               # the side whose leg is passing, knee bent and foot off the ground
    fwd = 0.17 * s * stride
    for side in (1, -1):
        hip = [0, side * 0.075 * s * b, 0.5 * s]
        if side == swing_leg:
            knee, foot, toe = [0.13 * s, side * 0.07 * s, 0.30 * s], [-0.03 * s, side * 0.07 * s, 0.115 * s], 0.035 * s
        elif stride * side > 0:                              # the leg in front: nearly straight, the heel coming down
            knee, foot, toe = [fwd * side * 0.52 + 0.015 * s, side * 0.07 * s, 0.275 * s], [fwd * side, side * 0.07 * s, 0.05 * s], 0.025 * s
        elif stride:                                         # the leg behind: bent, the heel lifting
            knee, foot, toe = [fwd * side * 0.30 + 0.03 * s, side * 0.07 * s, 0.26 * s], [fwd * side - 0.02 * s, side * 0.07 * s, 0.075 * s], -0.03 * s
        else:
            knee, foot, toe = [0.01 * s, side * 0.07 * s, 0.27 * s], [0, side * 0.07 * s, 0.045 * s], 0.0
        limb(m, hip, knee, 0.07 * s * b, 0.052 * s * b, leg)
        limb(m, knee, foot, 0.05 * s * b, 0.038 * s * b, leg)
        f = np.asarray(foot)
        limb(m, f + [-0.055 * s, 0, -0.018 * s - toe * 0.4], f + [0.10 * s, 0, -0.018 * s + toe * 0.6 - 0.006 * s], 0.036 * s, 0.03 * s, dark, 5)   # a shoe
    low = {"jacket": 0.47, "coat": 0.30, "long": 0.17, "skirt": 0.26}[coat]
    hem = {"jacket": 0.150, "coat": 0.172, "long": 0.176, "skirt": 0.215}[coat] * b
    body = [[low, hem], [0.50, 0.150 * b], [0.62, 0.122 * b], [0.74, 0.140 * b], [0.81, 0.148 * b], [0.838, 0.075], [0.862, 0.045]]
    spindle(m, (0.0, 0.0), [[z * s, r * s] for z, r in body], paint)
    z, hx = 0.855 * s, 0.012 * s
    head(m, s, hsh, z, hx, hair)
    for side in (1, -1):
        swing = -0.11 * s * stride * side                    # the arm goes against the leg of its side
        sh, el = [0.0, side * 0.158 * s * b, 0.795 * s], [swing * 0.45, side * 0.185 * s * b, 0.62 * s]
        hand = [swing + 0.03 * s, side * 0.18 * s * b, 0.46 * s]
        if carries == "umbrella" and side == 1:              # the hand holds the handle before the chest
            el, hand = [0.07 * s, side * 0.17 * s, 0.64 * s], [0.17 * s, side * 0.10 * s, 0.72 * s]
        if carries == "tote" and side == -1:                 # the arm that carries hangs still
            el, hand = [0.0, side * 0.185 * s * b, 0.62 * s], [0.02 * s, side * 0.185 * s * b, 0.46 * s]
        limb(m, sh, el, 0.044 * s * b, 0.036 * s * b, paint)
        limb(m, el, hand, 0.036 * s * b, 0.029 * s * b, paint)
        limb(m, hand, [hand[0] + 0.01, hand[1], hand[2] - 0.05 * s], 0.03 * s, 0.026 * s, pale, 5)   # a hand
    other = (6, hsh[0] + 5, hsh[1], CLOTH)
    if carries == "umbrella":
        x, y, top = 0.17 * s, 0.10 * s, 1.10 * s
        limb(m, [x, y, 0.66 * s], [x, y, top + 0.12], 0.02, 0.02, dark, 4)
        spindle(m, (x - 0.12, y - 0.06), [[top - 0.10, 0.62], [top + 0.04, 0.40], [top + 0.12, 0.0]], other, 8)
    elif carries == "bag":                                   # a bag at the hip, its strap over the other shoulder
        _plate(m, np.array([0.0, 0.0]), U, rect(-0.13, 0.13, 0.44 * s, 0.44 * s + 0.21), 0.165 * s * b, 0.165 * s * b + 0.09, 0.0, other)
        limb(m, [0.0, 0.18 * s * b, 0.56 * s], [0.02, -0.11 * s, 0.82 * s], 0.014, 0.014, other, 4)
    elif carries == "pack":
        _plate(m, np.array([0.0, 0.0]), U, rect(-0.155 * s * b - 0.13, -0.135 * s * b, 0.55 * s, 0.55 * s + 0.40), -0.14, 0.14, 0.0, other)
    elif carries == "tote":
        _plate(m, np.array([0.0, 0.0]), U, rect(-0.14, 0.18, 0.41 * s - 0.33, 0.41 * s - 0.03), -0.185 * s * b - 0.045, -0.185 * s * b + 0.045, 0.0, other)
        limb(m, [0.02 * s, -0.185 * s * b, 0.42 * s], [0.02, -0.185 * s * b, 0.41 * s - 0.03], 0.01, 0.01, other, 4)


def cyclist(m, hsh=(0, 0), tall=1.72):
    """A rider on the bicycle of streetlife.py, leaning to the bar."""
    paint, pale, leg = (6, *hsh, CLOTH), (6, *hsh, PALE), (6, *hsh, GLASS)
    add_bicycle(m, O, U, 0.0, hsh, hsh[0])
    hip = np.array([-0.20, 0.0, 0.99])
    for side, ped in ((1, [0.02, 0.30]), (-1, [-0.16, 0.48])):
        knee = [0.14 + ped[0] * 0.5, side * 0.10, ped[1] + 0.38]
        limb(m, hip + [0, side * 0.08, 0], knee, 0.068, 0.052, leg)
        limb(m, knee, [ped[0], side * 0.10, ped[1]], 0.05, 0.038, leg)
    sh = np.array([0.16, 0.0, 1.42])
    limb(m, hip, sh, 0.15, 0.17, paint, 8)
    for side in (1, -1):
        limb(m, sh + [0, side * 0.17, -0.03], [0.34, side * 0.22, 1.05], 0.042, 0.03, paint)
    spindle(m, (0.25, 0.0), [[1.47, 0.045], [1.50, 0.066], [1.55, 0.074], [1.60, 0.056], [1.625, 0.0]], pale)
    spindle(m, (0.24, 0.0), [[1.545, 0.078], [1.585, 0.082], [1.625, 0.062], [1.648, 0.0]], (6, *hsh, PALE if hsh[0] % 2 else YELLOW))   # a helmet


# ---------------------------------------------------------------- vehicles

def wheel(m, s, r, w0, w1, hsh):
    """A wheel across the vehicle from w0 to w1: a round tyre, and a pale hub that stands a little proud of it."""
    _plate(m, O, U, _disc(r, s, r, 14), w0, w1, 0.0, (6, *hsh, DARK))
    _plate(m, O, U, _disc(r * 0.52, s, r, 10), w0 - 0.012, w1 + 0.012, 0.0, (6, *hsh, PALE))


def slab(m, s0, s1, h0, h1, w0, w1, col):
    _plate(m, O, U, rect(s0, s1, h0, h1), w0, w1, 0.0, col)


def car(m, hsh=(0, 0), scale=1.0, kind="saloon"):
    """A car that drives: the parked car's plain shape, with a rounder body, round wheels, lamps and bumpers."""
    k, w = np.array([scale, 1.0]), 1.66
    paint, dark, glass = (6, *hsh, CAR), (6, *hsh, DARK), (6, *hsh, GLASS)
    body = {"saloon": [(-1.86, 0.30), (1.82, 0.30), (1.90, 0.46), (1.88, 0.66), (1.70, 0.76), (1.18, 0.81), (-1.50, 0.84), (-1.80, 0.80), (-1.90, 0.62), (-1.90, 0.42)],
            "hatch": [(-1.72, 0.30), (1.72, 0.30), (1.80, 0.46), (1.78, 0.68), (1.56, 0.80), (1.10, 0.84), (-1.66, 0.88), (-1.78, 0.66), (-1.78, 0.42)]}[kind]
    cabin = {"saloon": [(1.12, 0.80), (0.56, 1.30), (0.30, 1.36), (-0.86, 1.36), (-1.06, 1.30), (-1.52, 0.83)],
             "hatch": [(1.04, 0.83), (0.50, 1.36), (0.24, 1.42), (-1.30, 1.42), (-1.48, 1.34), (-1.68, 0.87)]}[kind]
    _plate(m, O, U, np.array(body) * k, -w / 2, w / 2, 0.0, paint)
    _plate(m, O, U, np.array(cabin) * k, -w / 2 + 0.13, w / 2 - 0.13, 0.0, paint)
    c = np.array(cabin)
    side = [(c[0][0] - 0.16, c[0][1] + 0.05), (c[1][0] - 0.05, c[1][1] - 0.06), (c[-2][0] + 0.06, c[-2][1] - 0.06), (c[-1][0] + 0.20, c[-1][1] + 0.05)]
    _plate(m, O, U, np.array(side) * k, -w / 2 + 0.118, w / 2 - 0.118, 0.0, glass)                                     # the side windows
    for (a0, a1), sgn in (((c[0], c[1]), 1), ((c[-1], c[-2]), -1)):                                                 # windscreen and rear window
        q = [(a0[0] + 0.012 * sgn, a0[1] + 0.03), (a1[0] + 0.012 * sgn, a1[1] - 0.04), (a1[0] - 0.02 * sgn, a1[1] - 0.04), (a0[0] - 0.02 * sgn, a0[1] + 0.03)]
        _plate(m, O, U, np.array(q) * k, -w / 2 + 0.22, w / 2 - 0.22, 0.0, glass)
    front, back = body[2][0] * scale, body[-1][0] * scale
    for y in (-0.55, 0.55):
        slab(m, front - 0.03, front + 0.03, 0.48, 0.70, y - 0.21, y + 0.21, (6, *hsh, HEAD))                       # head lamps
        slab(m, back - 0.03, back + 0.03, 0.54, 0.72, y - 0.20, y + 0.20, (6, *hsh, TAIL))                         # tail lamps
    slab(m, back - 0.03, front + 0.03, 0.26, 0.36, -w / 2 - 0.01, w / 2 + 0.01, dark)                               # sills and bumpers
    for s in (-1.17 * scale, 1.15 * scale):
        wheel(m, s, 0.30, -w / 2 - 0.02, w / 2 + 0.02, hsh)


def van(m, hsh=(0, 0)):
    """A small delivery van: a bonnet, a tall box with no side windows."""
    w, paint, dark, glass = 1.80, (6, *hsh, CAR), (6, *hsh, DARK), (6, *hsh, GLASS)
    _plate(m, O, U, [(-2.25, 0.30), (2.22, 0.30), (2.30, 0.50), (2.28, 0.84), (1.76, 1.04), (1.36, 1.84), (1.16, 1.92), (-2.20, 1.94), (-2.25, 1.86)], -w / 2, w / 2, 0.0, paint)
    _plate(m, O, U, [(1.66, 1.10), (1.36, 1.72), (0.62, 1.72), (0.62, 1.10)], -w / 2 - 0.012, w / 2 + 0.012, 0.0, glass)                       # the cab's windows
    _plate(m, O, U, [(1.76, 1.08), (1.40, 1.78), (1.37, 1.78), (1.73, 1.08)], -w / 2 + 0.16, w / 2 - 0.16, 0.0, glass)                         # the windscreen
    for y in (-0.6, 0.6):
        slab(m, 2.26, 2.33, 0.52, 0.76, y - 0.22, y + 0.22, (6, *hsh, HEAD))
        slab(m, -2.262, -2.22, 0.60, 0.90, y - 0.10, y + 0.10, (6, *hsh, TAIL))
    slab(m, -2.28, 2.33, 0.26, 0.38, -w / 2 - 0.01, w / 2 + 0.01, dark)
    for s in (-1.45, 1.50):
        wheel(m, s, 0.33, -w / 2 - 0.02, w / 2 + 0.02, hsh)


def bus(m, hsh=(0, 0)):
    """A city bus 12 m long, in one plain green: a low floor, windows all round, three doors on the right. No livery."""
    L, w, a = 12.0, 2.5, 6.0
    paint, dark, glass, pale = (6, *hsh, GREEN), (6, *hsh, DARK), (6, *hsh, GLASS), (6, *hsh, PALE)
    _plate(m, O, U, [(-a, 0.34), (a - 0.06, 0.34), (a, 0.62), (a, 2.50), (a - 0.14, 2.96), (-a + 0.06, 3.00), (-a, 2.90)], -w / 2, w / 2, 0.0, paint)
    slab(m, -a + 0.5, a - 0.8, 3.00, 3.10, -w / 2 + 0.30, w / 2 - 0.30, pale)                                       # what stands on the roof
    slab(m, -a - 0.01, a + 0.012, 0.30, 0.52, -w / 2 - 0.012, w / 2 + 0.012, dark)                                  # the skirt's dark foot
    doors = (a - 1.45, 0.35, -a + 2.5)
    for left in (True, False):                                                                                      # the windows, standing a little proud of the side
        w0, w1 = (w / 2 - 0.01, w / 2 + 0.015) if left else (-w / 2 - 0.015, -w / 2 + 0.01)
        for s in np.arange(-a + 0.35, a - 1.3, 1.42):
            if left or all(abs(s + 0.63 - d) > 1.3 for d in doors):
                slab(m, s, s + 1.26, 1.28, 2.38, w0, w1, glass)
    for d in doors:                                                                                                 # the doors: two glazed leaves
        for s in (d - 0.62, d + 0.02):
            slab(m, s, s + 0.60, 0.50, 2.36, -w / 2 - 0.02, -w / 2 + 0.01, glass)
        slab(m, d - 0.70, d + 0.70, 2.36, 2.46, -w / 2 - 0.02, -w / 2 + 0.01, dark)
    slab(m, a - 0.01, a + 0.016, 1.16, 2.40, -1.12, 1.12, glass)                                                    # the windscreen
    slab(m, a - 0.12, a - 0.094 + 0.02, 2.52, 2.86, -0.80, 0.80, (6, *hsh, YELLOW))                                 # where the line's number shows
    slab(m, -a - 0.016, -a + 0.01, 1.50, 2.36, -1.0, 1.0, glass)                                                    # the rear window
    for y in (-0.85, 0.85):
        slab(m, a - 0.01, a + 0.03, 0.62, 0.90, y - 0.26, y + 0.26, (6, *hsh, HEAD))
        slab(m, -a - 0.016, -a + 0.01, 0.9, 1.3, y - 0.12, y + 0.12, (6, *hsh, TAIL))
    for s in (a - 2.75, -a + 3.3):
        wheel(m, s, 0.49, -w / 2 - 0.02, w / 2 + 0.02, hsh)


def coach(m, hsh=(0, 0), cab=False):
    """A railway coach 22 m long, pale with a dark band at the windows; `cab`: with a driver's nose at its +x end. No livery."""
    L, w, paint, dark, glass = 22.0, 2.85, (6, *hsh, CAR), (6, *hsh, DARK), (6, *hsh, GLASS)
    a = L / 2 - 0.15
    nose = [(a - 1.9, 3.72), (a - 0.5, 2.55), (a, 1.55), (a, 1.02)] if cab else [(a, 3.72), (a, 1.02)]
    _plate(m, O, U, [(-a, 1.02), (-a, 3.72), *nose], -w / 2, w / 2, 0.0, paint)
    _plate(m, O, U, [(-a + 0.6, 0.42), (a - 0.6, 0.42), (a - 0.6, 1.02), (-a + 0.6, 1.02)], -w / 2 + 0.25, w / 2 - 0.25, 0.0, dark)   # the underframe
    end = a - (3.2 if cab else 1.3)
    slab(m, -a + 1.2, end, 1.86, 2.94, -w / 2 - 0.008, w / 2 + 0.008, (6, hsh[0] + 2, hsh[1], CAR))                                    # the band
    for s in np.arange(-a + 1.4, end - 1.3, 1.75):                                                                                    # the windows, either side
        slab(m, s, s + 1.25, 1.98, 2.82, -w / 2 - 0.018, w / 2 + 0.018, glass)
    for s in (-a + 0.62, end + 0.50):                                                                                                 # a door at each end
        slab(m, s - 0.40, s + 0.40, 1.10, 3.05, -w / 2 - 0.012, w / 2 + 0.012, (6, hsh[0] + 2, hsh[1], CAR))
    if cab:
        _plate(m, O, U, [(a - 1.72, 3.50), (a - 0.62, 2.60), (a - 0.72, 2.52), (a - 1.82, 3.42)], -w / 2 + 0.30, w / 2 - 0.30, 0.0, glass)   # the windscreen
    slab(m, -a, a - (1.9 if cab else 0), 3.72, 3.86, -w / 2 + 0.35, w / 2 - 0.35, dark)                                               # the roof's equipment
    for bogie in (-a + 3.4, a - 3.4):
        for s in (-1.25, 1.25):
            _plate(m, O, U, _disc(0.46, bogie + s, 0.46, 12), -0.86, -0.72, 0.0, dark)
            _plate(m, O, U, _disc(0.46, bogie + s, 0.46, 12), 0.72, 0.86, 0.0, dark)


TILE = 71
WALKERS = {   # tall, paint, coat, legs, build, hair, carries
    "walker_a": (1.72, (1, 11), "jacket", GLASS, 1.0, ("short", DARK), "pack"),
    "walker_b": (1.62, (4, 23), "coat", DARK, 0.96, ("long", WOOD), "bag"),
    "walker_c": (1.84, (7, 5), "long", DARK, 1.06, ("hat", DARK), None),
    "walker_d": (1.68, (2, 40), "jacket", METAL, 1.0, ("short", TILE), "tote"),
    "walker_e": (1.76, (9, 8), "coat", WOOD, 1.0, ("beret", RED), None),
    "walker_f": (1.66, (8, 31), "skirt", DARK, 0.96, ("long", DARK), "bag"),
    "walker_g": (1.78, (5, 2), "jacket", DARK, 1.04, ("short", PALE), None),
    "walker_h": (1.60, (10, 14), "skirt", GLASS, 0.98, ("short", YELLOW), "tote"),
    "walker_i": (1.74, (3, 19), "coat", GLASS, 1.0, ("short", WOOD), "pack"),
    "walker_j": (1.70, (11, 27), "long", DARK, 1.0, ("beret", DARK), None),
    "child": (1.18, (2, 9), "jacket", GLASS, 1.1, ("short", WOOD), "pack"),
    "child_b": (1.05, (8, 3), "skirt", DARK, 1.12, ("long", YELLOW), None),
    "umbrella": (1.70, (0, 17), "coat", DARK, 1.0, ("short", DARK), "umbrella"),
    "umbrella_b": (1.64, (6, 6), "long", DARK, 0.97, ("long", TILE), "umbrella"),
}
MODELS = {
    "cyclist": lambda m: cyclist(m, (1, 3)), "cyclist_b": lambda m: cyclist(m, (4, 6)),
    "car_a": lambda m: car(m, (0, 1)), "car_b": lambda m: car(m, (2, 4), 1.0, "hatch"), "car_c": lambda m: car(m, (4, 2), 0.92, "hatch"),
    "car_d": lambda m: car(m, (6, 3), 1.06), "car_e": lambda m: car(m, (5, 7)), "car_f": lambda m: car(m, (1, 5), 0.96, "hatch"), "car_g": lambda m: car(m, (3, 8)),
    "van": lambda m: van(m, (0, 6)), "van_b": lambda m: van(m, (1, 2)),
    "bus": bus,
    "coach": coach, "coach_cab": lambda m: coach(m, cab=True),
}
for _i in range(16):
    MODELS[f"seated{_i}"] = lambda m, i=_i: seated(m, i)
for _k, (_t, _h, _c, _l, _b, _hr, _ca) in WALKERS.items():
    for _p in STEP + ("0",):
        MODELS[_k + _p] = lambda m, t=_t, h=_h, c=_c, l=_l, b=_b, hr=_hr, ca=_ca, p=_p: walker(m, t, h, p, c, legs=l, build=b, hair=hr, carries=ca)


def models() -> dict:
    """Write every model and the list of them."""
    from .export import Mesh, meshopt, write_glb
    DIR.mkdir(parents=True, exist_ok=True)
    out, tmp = {}, DIR / "_tmp.glb"
    for name, make in MODELS.items():
        m = Mesh()
        make(m)
        pos, nrm, col, uv0, uv1, idx = m.arrays()
        col = col.copy(); col[:, 0] = col[:, 0] * 40                      # the class, as the cells store it
        write_glb(tmp, np.column_stack([pos[:, 0], pos[:, 2], -pos[:, 1]]), np.column_stack([nrm[:, 0], nrm[:, 2], -nrm[:, 1]]), col, uv0, uv1, idx, {"name": name})
        meshopt(tmp, DIR / f"{name}.glb")
        out[name] = {"file": f"life/{name}.glb", "triangles": int(len(idx) // 3), "length": round(float(pos[:, 0].max() - pos[:, 0].min()), 2),
                     "height": round(float(pos[:, 2].max()), 2)}
    tmp.unlink(missing_ok=True)
    (DIR / "models.json").write_text(json.dumps(out, indent=1))
    return out


# ---------------------------------------------------------------- the network they move on

DRIVE = {"primary": (450, 8.3, 4), "primary_link": (200, 7.0, 2), "secondary": (300, 8.3, 2), "secondary_link": (150, 7.0, 2), "tertiary": (180, 7.5, 2),
         "tertiary_link": (100, 7.0, 2), "residential": (60, 6.5, 2), "unclassified": (60, 6.5, 2), "living_street": (15, 4.0, 2), "busway": (0, 7.5, 1)}
#        class: (cars an hour each way when no sensor counts the street, the pace in m/s, lanes when the map gives none)
WALK = {"footway", "pedestrian", "path", "living_street"}
LANE = 1.6            # m: half a lane, what a car keeps to the right of the axis of a two-way street for each of its lanes
TRIM = 5.0            # m: a lane stops this far short of a crossing; the viewer draws the turn across it
STOP_REACH = 16.0     # m: a bus stop belongs to the lane that passes this close with the stop on its right
LINE_REACH = 700.0    # m: two stops of a line are joined along the streets when no further apart than this
SENSOR_REACH = 10.0   # m: a counted stretch gives its flow to the street it lies along within this
INTO_WALL = 0.6       # m: a mapped path that runs this far through a building is not walked (a passage the model does not open)
SMALL_NET = 150.0     # m: a piece of pavement network shorter than this, cut off from the rest, is left out
ON_QUAY = 0.5         # the share of a lane's length on a lower quay from which it is the quay's
MEET = 0.6            # m: where a way crosses the outline of a lower quay, the two levels this close are one ground (a ramp)


def _offset(pts: np.ndarray, off: float) -> np.ndarray:
    """The line moved `off` to its right, corner by corner."""
    if off == 0:
        return pts
    d = np.diff(pts, axis=0)
    d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
    n = np.column_stack([d[:, 1], -d[:, 0]])                                 # to the right of the way one goes
    at = np.vstack([n[:1], n[:-1] + n[1:], n[-1:]])
    at /= np.maximum(np.linalg.norm(at, axis=1), 1e-9)[:, None]
    cos = np.concatenate([[1.0], np.clip((n[:-1] * n[1:]).sum(1), -1, 1), [1.0]])
    return pts + at * (off / np.maximum(np.sqrt((1 + cos) / 2), 0.5))[:, None]


def _cut(line, t0: float, t1: float):
    from shapely.ops import substring
    return substring(line, t0, line.length - t1)


def _pieces(ways: list[dict], ox: float, oy: float, ground):
    """Each way cut at the nodes it shares with another, and at the area's edge: (first node, last node, line, tags)."""
    from collections import Counter
    from shapely.geometry import LineString
    from .common import TO_L93
    use = Counter(n for e in ways for n in set(e["nodes"]))
    fresh = iter(range(-1, -10**9, -1))
    for e in ways:
        xy = [TO_L93.transform(p["lon"], p["lat"]) for p in e["geometry"]]
        xy = [(x - ox, y - oy) for x, y in xy]
        start = 0
        for i in range(1, len(xy)):
            if i < len(xy) - 1 and use[e["nodes"][i]] < 2:
                continue
            a, b, line = e["nodes"][start], e["nodes"][i], LineString(xy[start:i + 1])
            start = i
            if line.length < 0.5:
                continue
            if not ground.contains(line):
                part = line.intersection(ground)
                parts = [g for g in getattr(part, "geoms", [part]) if g.geom_type == "LineString" and g.length > 2]
                if not parts:
                    continue
                part = max(parts, key=lambda g: g.length)
                a = a if part.coords[0] == line.coords[0] else next(fresh)       # an end at the area's edge joins nothing
                b = b if part.coords[-1] == line.coords[-1] else next(fresh)
                line = part
            yield a, b, line, e.get("tags", {})


def _levels():
    """The two levels the viewer stands things on, read as it reads them (web/src/world.ts): the street's heightfield,
    bilinear, and a river's lower quays on the two triangles of each square; None where the area has no quay."""
    from .common import OUT as OUT_
    index = json.loads((OUT_ / "cells" / "index.json").read_text())
    g = index["ground"]
    hf = np.frombuffer((OUT_ / "cells" / g["file"]).read_bytes(), "<i2").reshape(g["ny"], g["nx"]).astype(float) / 100

    def street(x, y):
        fx = min(max((x - g["x0"]) / g["res"], 0), g["nx"] - 1.001)
        fy = min(max((y - g["y0"]) / g["res"], 0), g["ny"] - 1.001)
        i, j = int(fx), int(fy)
        tx, ty = fx - i, fy - j
        return (hf[j, i] * (1 - tx) + hf[j, i + 1] * tx) * (1 - ty) + (hf[j + 1, i] * (1 - tx) + hf[j + 1, i + 1] * tx) * ty
    if not g.get("low") or not (OUT_ / "cells" / g["low"]).exists():
        return street, None
    lg = g["low_grid"]
    lf = np.frombuffer((OUT_ / "cells" / g["low"]).read_bytes(), "<i2").reshape(lg["ny"], lg["nx"]).astype(float) / 100

    def low(x, y):
        u = min(max((x - lg["x0"]) / lg["res"], 0), lg["nx"] - 1.001)
        v = min(max((y - lg["y0"]) / lg["res"], 0), lg["ny"] - 1.001)
        i, j = int(u), int(v)
        fx, fy = u - i, v - j
        z00, z10, z01, z11 = lf[j, i], lf[j, i + 1], lf[j + 1, i], lf[j + 1, i + 1]
        return z00 + fx * (z10 - z00) + fy * (z01 - z00) if fx + fy <= 1 else z11 + (1 - fx) * (z01 - z11) + (1 - fy) * (z10 - z11)
    return street, low


def _on_quays(line, quay, street_at, quay_at):
    """A way cut where it crosses the outline of the lower quays: [(piece, on the quay, joined to the next)], in order.
    Two pieces are joined where the street's level and the quay's meet within MEET at the cut (a ramp), and not where
    a wall stands between them."""
    from shapely.ops import split
    try:
        parts = [g for g in split(line, quay.boundary).geoms if g.length > 1e-6]
    except Exception:
        parts = [line]
    out = []
    for k, g in enumerate(parts):
        mid = g.interpolate(0.5, normalized=True)
        low = bool(quay.contains(mid))
        if k + 1 < len(parts):
            x, y = g.coords[-1]
            joined = quay_at is None or abs(street_at(x, y) - quay_at(x, y)) < MEET
        else:
            joined = True
        out.append((g, low, joined))
    return out


def net() -> dict:
    """out/life/net.json: the lanes the cars, cyclists and buses keep to, and the pavements the walkers keep to."""
    import heapq
    from collections import defaultdict
    import shapely
    from shapely.geometry import LineString, Point, Polygon
    from . import bells, osm
    from .common import load_origin
    ox, oy = load_origin()
    col = json.loads((OUT / "collision.json").read_text())
    ground = shapely.union_all([Polygon(r[0], r[1:]) for r in col["bounds"]]).buffer(-1.0)
    solid = [Polygon(b["rings"][0], b["rings"][1:]) for b in col["buildings"]] + [Polygon(p[0], p[1:]) for p in col.get("water", []) + col.get("closed", [])]
    solid = [g if g.is_valid else g.buffer(0) for g in solid]
    walls = shapely.STRtree(solid)
    # a river's lower quays (export: collision.json `low`): what keeps to a way that lies on them stands on the quay,
    # not on the street's level carried over it, whatever bridge passes overhead
    quay = shapely.union_all([Polygon(r[0], r[1:]).buffer(0) for r in col.get("low", [])] or [Polygon()])
    shapely.prepare(quay)
    on_quay = lambda line, t: (not quay.is_empty and t.get("bridge") in (None, "no") and line.intersects(quay)
                               and line.intersection(quay).length > ON_QUAY * line.length)
    street_at, quay_at = _levels()
    els = [e for e in osm._elements() if e["type"] == "way" and "geometry" in e and "highway" in e.get("tags", {})]
    no = lambda t, *keys: any(t.get(k) in ("no", "private") for k in keys)
    under = lambda t: t.get("tunnel") in ("yes", "building_passage") or t.get("covered") == "yes" or t.get("indoor") == "yes" or t.get("area") == "yes"

    # ---- the lanes
    busy = json.loads((OUT / "busyness.json").read_text()) if (OUT / "busyness.json").exists() else {"arcs": [], "city": {}}
    arcs = [LineString(a["line"]) for a in busy["arcs"]]
    day = [h + 24 * d for d in range(5) for h in range(8, 20)]
    flow = [float(np.mean([a["week"][h] for h in day])) for a in busy["arcs"]]
    sensors = shapely.STRtree(arcs) if arcs else None
    roads = [e for e in els if e["tags"]["highway"] in DRIVE and not under(e["tags"]) and not no(e["tags"], "access")]
    lanes, counted = [], 0
    for a, b, line, t in _pieces(roads, ox, oy, ground):
        cls = t["highway"]
        q0, pace, n0 = DRIVE[cls]
        only_bus = cls == "busway" or no(t, "motor_vehicle", "vehicle", "motorcar")
        if only_bus and not (cls == "busway" or t.get("bus") in ("yes", "designated") or t.get("psv") in ("yes", "designated")):
            continue
        one = t.get("oneway") in ("yes", "true", "1", "-1") or t.get("junction") == "roundabout"
        if t.get("oneway") == "-1":
            a, b, line = b, a, line.reverse()
        try:
            n = max(1, int(str(t.get("lanes", n0 if not one else 1)).split(";")[0]))
        except ValueError:
            n = n0
        q = float(q0)
        if sensors is not None and not only_bus:
            got = [flow[i] for i in {int(sensors.nearest(line.interpolate(f, normalized=True))) for f in (0.25, 0.5, 0.75)}
                   if arcs[i].distance(line.interpolate(0.5, normalized=True)) < SENSOR_REACH]
            if got and max(got) > 0.15 * q0:                       # a sensor that says a boulevard is empty is out of order
                q, counted = max(got) * (1.0 if one else 0.6), counted + 1
        off = 0.0 if one else float(np.clip(n / 2 * LANE, LANE, 3.4))
        for a_, b_, ln in ((a, b, line),) + (() if one else ((b, a, line.reverse()),)):
            trim = min(TRIM + off, 0.3 * ln.length)
            pts = _offset(np.asarray(_cut(ln, trim, trim).simplify(0.25).coords), off)
            lanes.append({"a": a_, "b": b_, "pts": pts, "len": float(np.linalg.norm(np.diff(pts, axis=0), axis=1).sum()), "q": 0.0 if only_bus else q,
                          "v": pace, "only": only_bus, "ring": t.get("junction") in ("roundabout", "circular"), "twin": None if one else len(lanes) + (1 if a_ == a else -1), "bus": set(), "stops": [], "name": t.get("name", ""),
                          "low": on_quay(ln, t)})
    # a lane that leads nowhere but back (a dead end, or the area's edge) is kept: a car drives to its end and is gone
    out = defaultdict(list)
    for i, e in enumerate(lanes):
        out[e["a"]].append(i)
    ends = sum(e["len"] for e in lanes if not any(j != e["twin"] for j in out[e["b"]]))
    renum = {i: i for i in range(len(lanes))}

    # ---- the buses: each stop on the lane that passes it, and the lanes between two stops of one line
    stops = osm.nodes(lambda t: t.get("highway") == "bus_stop" and t.get("route_ref"))
    lines_ = [LineString(e["pts"]) for e in lanes]
    lane_tree = shapely.STRtree(lines_) if lines_ else None
    at_stop = defaultdict(set)
    for _, s in stops.iterrows():
        p = Point(s.geometry.x - ox, s.geometry.y - oy)
        best = None
        for i in (lane_tree.query(p.buffer(STOP_REACH)) if lane_tree is not None else []):
            ln, d = lines_[int(i)], lines_[int(i)].distance(p)
            along = ln.project(p)
            p0, p1 = ln.interpolate(max(along - 0.5, 0)), ln.interpolate(min(along + 0.5, ln.length))
            right = (p1.x - p0.x) * (p.y - p0.y) - (p1.y - p0.y) * (p.x - p0.x) < 0
            if right and d < STOP_REACH and 1 < along < ln.length - 1 and (best is None or d < best[0]):
                best = (d, int(i), along)
        if best:
            refs = sorted({r.strip() for r in str(s.tags["route_ref"]).replace(",", ";").split(";") if r.strip()})
            lanes[best[1]]["stops"].append([round(best[2], 1), refs])
            for r in refs:
                at_stop[r].add(best[1])
    for ref, where in at_stop.items():
        if len(where) < 2:
            continue
        for e0 in where:
            dist, prev, heap, goal = {e0: 0.0}, {}, [(0.0, e0)], None
            while heap:
                d, i = heapq.heappop(heap)
                if d > dist.get(i, 1e9):
                    continue
                if i != e0 and i in where:
                    goal = i
                    break
                for j in out[lanes[i]["b"]]:
                    nd = d + lanes[j]["len"] + 12
                    if j != lanes[i]["twin"] and nd < LINE_REACH and nd < dist.get(j, 1e9):
                        dist[j], prev[j] = nd, i
                        heapq.heappush(heap, (nd, j))
            lanes[e0]["bus"].add(ref)
            while goal is not None:
                lanes[goal]["bus"].add(ref)
                goal = prev.get(goal)
    for e in lanes:
        e["stops"] = sorted([s, [r for r in refs if r in e["bus"]]] for s, refs in e["stops"] if any(r in e["bus"] for r in refs))

    # ---- the pavements
    paths = [e for e in els if e["tags"]["highway"] in WALK and not under(e["tags"]) and not no(e["tags"], "access", "foot")
             and e["tags"].get("level", "0") in ("0", "") and e["tags"].get("footway") != "access_aisle"]
    walks, shut, walled = [], 0.0, 0
    fresh = iter(range(-10**9, -2 * 10**9, -1))
    for a, b, line, t in _pieces(paths, ox, oy, ground):
        inside = sum(line.intersection(solid[int(i)]).length for i in walls.query(line, predicate="intersects"))
        if inside > INTO_WALL:
            shut += line.length
            continue
        near = walls.query_nearest(line, max_distance=1.0, all_matches=False)
        room = min([line.distance(solid[int(i)]) for i in near], default=1.0)      # a walker keeps this side of the walls
        c, room = int(t.get("footway") == "crossing"), float(np.clip(room - 0.35, 0.0, 0.6))
        # a way that runs onto a river's lower quay: the stretch on the quay is the quay's, the rest the street's, and the
        # two are one way only where their levels meet (a ramp). Where a quay wall stands between them the way is cut
        # there and a walker turns back at the wall: walked through, it went on over the quay at the street's level
        pieces = _on_quays(line, quay, street_at, quay_at) if not quay.is_empty and t.get("bridge") in (None, "no") and line.intersects(quay) else [(line, False, True)]
        at = [a] + [None] * (len(pieces) - 1) + [b]
        for k in range(1, len(pieces)):
            at[k] = next(fresh)
            if not pieces[k - 1][2]:
                walled += 1
        for k, (ln, low, _) in enumerate(pieces):
            if ln.length < 0.5:
                continue
            a_ = at[k] if k == 0 or pieces[k - 1][2] else next(fresh)
            walks.append({"a": a_, "b": at[k + 1], "line": ln.simplify(0.25), "c": c + 2 * int(low), "room": room})
    # the pieces that hang together; a scrap of path cut off from the rest is not walked
    root = {}
    def find(n):
        while root.setdefault(n, n) != n:
            root[n] = n = root[root[n]]
        return n
    for w in walks:
        root[find(w["a"])] = find(w["b"])
    size = defaultdict(float)
    for w in walks:
        size[find(w["a"])] += w["line"].length
    scraps = sum(w["line"].length for w in walks if size[find(w["a"])] < SMALL_NET)
    walks = [w for w in walks if size[find(w["a"])] >= SMALL_NET]

    ids = {}
    nid = lambda n: ids.setdefault(n, len(ids))
    dm = lambda pts: [int(round(v * 10)) for xy in pts for v in xy[:2]]
    refs = sorted({r for e in lanes for r in e["bus"]}, key=lambda r: (len(r), r))
    data = {
        "units": "decimetres, local x east and y north",
        "week": {k: busy.get("city", {}).get(k, []) for k in ("cars", "bikes")},
        "lines": refs,
        # a lane: [from, to, the lane the other way or -1, cars an hour by day, pace in dm/s, 1 when for buses only + 2 when part of a
        # roundabout + 4 when on a river's lower quay, lines, stops, points]
        "lanes": [[nid(("r", e["a"])), nid(("r", e["b"])), renum.get(e["twin"], -1) if e["twin"] is not None else -1, int(round(e["q"])), int(round(e["v"] * 10)), int(e["only"]) + 2 * int(e["ring"]) + 4 * int(e["low"]),
                   [refs.index(r) for r in sorted(e["bus"])], [[int(round(s * 10)), [refs.index(r) for r in rr]] for s, rr in e["stops"]], dm(e["pts"])] for e in lanes],
        # a path: [from, to, 1 when it is a crossing + 2 when on a river's lower quay, how far to either side of it a walker may keep, points]
        "paths": [[nid(("w", w["a"])), nid(("w", w["b"])), w["c"], int(round(w["room"] * 10)), dm(w["line"].coords)] for w in walks],
    }
    DIR.mkdir(parents=True, exist_ok=True)
    (DIR / "net.json").write_text(json.dumps(data, separators=(",", ":")))
    stats = {"lanes": len(lanes), "lanes_km": round(sum(e["len"] for e in lanes) / 1000, 1), "dead_end_km": round(ends / 1000, 1),
             "counted": counted, "bus_lines": refs, "bus_stops": sum(len(e["stops"]) for e in lanes), "bus_stops_listed": int(len(stops)),
             "bus_km": round(sum(e["len"] for e in lanes if e["bus"]) / 1000, 1),
             "paths": len(walks), "paths_km": round(sum(w["line"].length for w in walks) / 1000, 1), "crossings": sum(w["c"] & 1 for w in walks),
             "quay_km": round(sum(w["line"].length for w in walks if w["c"] & 2) / 1000, 2), "quay_walls": walled,
             "through_walls_km": round(shut / 1000, 2), "scraps_km": round(scraps / 1000, 2), "bytes": (DIR / "net.json").stat().st_size}
    seat_file = DIR / "seats.json"
    seats = json.loads(seat_file.read_text()) if seat_file.exists() else []
    towers = bells.towers(ox, oy)
    (DIR / "bells.json").write_text(json.dumps(towers, ensure_ascii=False))
    stats.update(seats=len(seats), bench_seats=sum(s[4] < 0 for s in seats), bells=len(towers))
    (DIR / "stats.json").write_text(json.dumps(stats))
    return stats


def run() -> dict:
    """The step: the models, when this file is newer than they are, and the network."""
    from pathlib import Path
    listed = DIR / "models.json"
    if not listed.exists() or listed.stat().st_mtime < Path(__file__).stat().st_mtime:
        models()
    return net()


if __name__ == "__main__":
    if sys.argv[1:] == ["models"]:
        for k, v in models().items():
            print(f"{k:12s} {v['triangles']:5d} triangles, {v['length']} m long, {v['height']} m high")
    elif not sys.argv[1:]:
        print(json.dumps(run(), indent=1))
    else:
        raise SystemExit(__doc__)
