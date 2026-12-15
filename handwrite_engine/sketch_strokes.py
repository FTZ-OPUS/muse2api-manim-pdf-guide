"""Hand-drawn math diagram / sketch stroke generator for exam answer sheets.

Draws coordinate axes, curves, arcs, dashed lines, points, arrows, and handwritten
labels stroke-by-stroke with subtle human wobble (never sterile CAD geometry).
"""
import math
import random
from typing import Dict, List, Tuple

from hanzi_strokes import catmull_rom_chain, prefetch_hanzi
from layout_engine import (
    TimedStroke, INK_BLUE_BLACK, INK_RED, _add_stroke,
)
from latex_parser import parse_math_latex, parse_mixed_line

INK_TEAL = (24, 118, 110)   # Optional third teacher pen color for auxiliary curves


def _parse_color(name: str) -> Tuple[int, int, int]:
    c = (name or "ink").lower()
    if c in ("red", "highlight"):
        return INK_RED
    if c in ("teal", "green", "aux"):
        return INK_TEAL
    return INK_BLUE_BLACK


def _wobble_line(
    p0: Tuple[float, float], p1: Tuple[float, float], rng: random.Random, amp: float = 1.4
) -> List[Tuple[float, float]]:
    L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    segs = max(2, int(L / 45))
    pts = [p0]
    for i in range(1, segs):
        u = i / segs
        x = p0[0] + (p1[0] - p0[0]) * u + rng.uniform(-amp, amp)
        y = p0[1] + (p1[1] - p0[1]) * u + rng.uniform(-amp, amp)
        pts.append((x, y))
    pts.append(p1)
    return catmull_rom_chain(pts, samples_per_seg=6)


def emit_sketch(
    spec: dict,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    t: float,
    rng: random.Random,
    out: List[TimedStroke],
    speed: float = 1.35,
) -> float:
    """Emit timed hand-drawn sketch strokes inside [box_x, box_x+box_w] x [box_y, box_y+box_h]."""
    xlim = spec.get("xlim") or [-3.0, 3.0]
    ylim = spec.get("ylim") or [-3.0, 3.0]
    x_min, x_max = float(xlim[0]), float(xlim[1])
    y_min, y_max = float(ylim[0]), float(ylim[1])

    pad = 36.0
    pw = max(60.0, box_w - 2 * pad)
    ph = max(60.0, box_h - 2 * pad)

    # Preserve aspect ratio if equal_aspect is true (default True for circles/geometry)
    if spec.get("equal_aspect", True):
        scale = min(pw / max(x_max - x_min, 1e-6), ph / max(y_max - y_min, 1e-6))
        cx_data = 0.5 * (x_min + x_max)
        cy_data = 0.5 * (y_min + y_max)
        cx_px = box_x + box_w * 0.5
        cy_px = box_y + box_h * 0.5

        def to_px(dx: float, dy: float) -> Tuple[float, float]:
            return (cx_px + (dx - cx_data) * scale, cy_px - (dy - cy_data) * scale)
    else:
        def to_px(dx: float, dy: float) -> Tuple[float, float]:
            ux = (dx - x_min) / max(x_max - x_min, 1e-6)
            uy = (dy - y_min) / max(y_max - y_min, 1e-6)
            return (box_x + pad + ux * pw, box_y + box_h - pad - uy * ph)

    # 1. Coordinate axes (if requested)
    if spec.get("axes", True):
        ax_col = INK_BLUE_BLACK
        # x-axis
        p_xl, p_xr = to_px(x_min, 0.0), to_px(x_max, 0.0)
        t = _add_stroke(_wobble_line(p_xl, p_xr, rng, 1.0), t, 2.7, out, ax_col, rng, speed)
        # x arrow
        ax_tip = p_xr
        t = _add_stroke(
            catmull_rom_chain([(ax_tip[0] - 14, ax_tip[1] - 7), ax_tip, (ax_tip[0] - 14, ax_tip[1] + 7)], 5),
            t, 2.5, out, ax_col, rng, speed
        )
        # x label
        t = parse_math_latex("x").emit(ax_tip[0] + 6, ax_tip[1] + 10, 28.0, t, rng, out, ax_col, speed)

        # y-axis
        p_yb, p_yt = to_px(0.0, y_min), to_px(0.0, y_max)
        t = _add_stroke(_wobble_line(p_yb, p_yt, rng, 1.0), t, 2.7, out, ax_col, rng, speed)
        ay_tip = p_yt
        t = _add_stroke(
            catmull_rom_chain([(ay_tip[0] - 7, ay_tip[1] + 14), ay_tip, (ay_tip[0] + 7, ay_tip[1] + 14)], 5),
            t, 2.5, out, ax_col, rng, speed
        )
        t = parse_math_latex("y").emit(ay_tip[0] + 10, ay_tip[1] + 12, 28.0, t, rng, out, ax_col, speed)

        # Origin O
        o_px = to_px(0.0, 0.0)
        t = parse_math_latex("O").emit(o_px[0] - 26, o_px[1] + 24, 24.0, t, rng, out, ax_col, speed)
        t += 0.16 / speed

    # 2. Drawing elements in sequence
    for el in spec.get("elements") or []:
        etype = str(el.get("type") or "").lower()
        col = _parse_color(el.get("color", "ink"))
        w = float(el.get("width", 3.0))

        if etype == "arc":
            cx, cy = float(el.get("cx", 0.0)), float(el.get("cy", 0.0))
            r = float(el.get("r", 1.0))
            a0 = math.radians(float(el.get("a0", 0.0)))
            a1 = math.radians(float(el.get("a1", 360.0)))
            n_pts = max(14, int(abs(a1 - a0) * 14))
            raw = []
            for i in range(n_pts + 1):
                a = a0 + (a1 - a0) * i / n_pts
                px, py = to_px(cx + r * math.cos(a), cy + r * math.sin(a))
                raw.append((px + rng.uniform(-1.2, 1.2), py + rng.uniform(-1.2, 1.2)))
            t = _add_stroke(catmull_rom_chain(raw, 4), t, w, out, col, rng, speed)
            t += 0.08 / speed

        elif etype == "curve":
            pts_data = el.get("points") or []
            if len(pts_data) >= 2:
                raw = []
                for p in pts_data:
                    px, py = to_px(float(p[0]), float(p[1]))
                    raw.append((px + rng.uniform(-1.0, 1.0), py + rng.uniform(-1.0, 1.0)))
                t = _add_stroke(catmull_rom_chain(raw, 5), t, w, out, col, rng, speed)
                t += 0.08 / speed

        elif etype == "line":
            p0 = to_px(float(el["x0"]), float(el["y0"]))
            p1 = to_px(float(el["x1"]), float(el["y1"]))
            if el.get("dashed"):
                L = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
                step = 18.0
                n_dash = max(2, int(L / step))
                for i in range(0, n_dash, 2):
                    u0 = i / n_dash
                    u1 = min(1.0, (i + 1.15) / n_dash)
                    d0 = (p0[0] + (p1[0] - p0[0]) * u0, p0[1] + (p1[1] - p0[1]) * u0)
                    d1 = (p0[0] + (p1[0] - p0[0]) * u1, p0[1] + (p1[1] - p0[1]) * u1)
                    t = _add_stroke(_wobble_line(d0, d1, rng, 0.6), t, w * 0.85, out, col, rng, speed * 1.4)
            else:
                t = _add_stroke(_wobble_line(p0, p1, rng, 1.1), t, w, out, col, rng, speed)
            if el.get("arrow"):
                ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
                b1 = (p1[0] - 13 * math.cos(ang - 0.45), p1[1] - 13 * math.sin(ang - 0.45))
                b2 = (p1[0] - 13 * math.cos(ang + 0.45), p1[1] - 13 * math.sin(ang + 0.45))
                t = _add_stroke(catmull_rom_chain([b1, p1, b2], 4), t, w * 0.9, out, col, rng, speed)

        elif etype in ("dot", "hole"):
            px, py = to_px(float(el["x"]), float(el["y"]))
            rad = float(el.get("r_px", 5.5))
            ring = [
                (px + rad * math.cos(2 * math.pi * i / 12), py + rad * math.sin(2 * math.pi * i / 12))
                for i in range(13)
            ]
            t = _add_stroke(catmull_rom_chain(ring, 3), t, 2.6 if etype == "hole" else 4.2, out, col, rng, speed * 1.2)

        elif etype == "label":
            px, py = to_px(float(el["x"]), float(el["y"]))
            txt = str(el.get("text") or "")
            sz = float(el.get("size", 26.0))
            if txt:
                prefetch_hanzi(txt)
                if "$" in txt:
                    rows = parse_mixed_line(txt, 320.0, sz)
                    node = rows[0] if rows else parse_math_latex("")
                elif any("\u4e00" <= c <= "\u9fff" for c in txt):
                    rows = parse_mixed_line(txt, 320.0, sz)
                    node = rows[0] if rows else parse_math_latex("")
                else:
                    node = parse_math_latex(txt)
                t = node.emit(px, py, sz, t, rng, out, col, speed)
                t += 0.08 / speed

    return t + 0.30 / speed
