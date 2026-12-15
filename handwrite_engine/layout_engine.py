"""Composable handwritten math & Chinese layout engine with realistic human timing."""
import math
import random
from dataclasses import dataclass, field
from typing import List, Tuple, Union

from hanzi_strokes import get_hanzi_strokes
from math_strokes import get_math_glyph, catmull_rom_chain

Point = Tuple[float, float]
Stroke = List[Point]

INK_BLUE_BLACK = (30, 65, 108)   # Classic Chinese exam blue-black gel/fountain pen
INK_RED = (196, 52, 52)          # Teacher red pen for key formula underline / answer box


@dataclass
class TimedStroke:
    points: Stroke          # pixel coordinates on virtual page
    t0: float               # start time (seconds)
    t1: float               # end time (seconds)
    width: float            # base stroke radius/width in px
    color: Tuple[int, int, int] = INK_BLUE_BLACK


@dataclass
class BBox:
    x: float
    y: float
    w: float
    ascent: float
    descent: float


class Node:
    def measure(self, size: float) -> Tuple[float, float, float]:
        """Return (width, ascent, descent) relative to baseline y=0."""
        raise NotImplementedError

    def emit(
        self,
        x: float,
        baseline_y: float,
        size: float,
        t: float,
        rng: random.Random,
        out: List[TimedStroke],
        color: Tuple[int, int, int] = INK_BLUE_BLACK,
        speed: float = 1.0,
    ) -> float:
        """Emit timed strokes and return updated time t."""
        raise NotImplementedError


def _stroke_len(pts: Stroke) -> float:
    total = 0.0
    for i in range(1, len(pts)):
        dx = pts[i][0] - pts[i - 1][0]
        dy = pts[i][1] - pts[i - 1][1]
        total += math.hypot(dx, dy)
    return total


def _add_stroke(
    pts: Stroke,
    t: float,
    width: float,
    out: List[TimedStroke],
    color: Tuple[int, int, int],
    rng: random.Random,
    speed: float = 1.0,
) -> float:
    if len(pts) < 2:
        return t
    L = _stroke_len(pts)
    dur = (0.048 + 0.0019 * L) * rng.uniform(0.88, 1.14) / speed
    out.append(TimedStroke(points=pts, t0=t, t1=t + dur, width=width, color=color))
    return t + dur + rng.uniform(0.020, 0.042) / speed


def _is_cjk(ch: str) -> bool:
    return "\u4e00" <= ch <= "\u9fff"


class Text(Node):
    """Mixed Chinese + math symbols/digits/Latin text."""
    def __init__(self, s: str, scale: float = 1.0, color: Tuple[int, int, int] = None):
        self.s = s
        self.scale = scale
        self.color = color

    def _char_advance(self, ch: str, sz: float) -> float:
        if _is_cjk(ch):
            return sz * 0.96
        if ch == " ":
            return sz * 0.30
        from math_strokes import GLYPHS
        if ch in GLYPHS:
            return GLYPHS[ch][0] * sz
        return sz * 0.40

    def measure(self, size: float) -> Tuple[float, float, float]:
        sz = size * self.scale
        w = sum(self._char_advance(ch, sz) for ch in self.s)
        return (w, sz * 0.85, sz * 0.22)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        sz = size * self.scale
        use_color = self.color or color
        cur_x = x
        stroke_w = max(2.6, sz * 0.084)
        for ch in self.s:
            if ch == " ":
                cur_x += sz * 0.30
                t += 0.025 / speed
                continue
            if _is_cjk(ch):
                raw_strokes = get_hanzi_strokes(ch, rng)
                top_y = baseline_y - sz * 0.84
                box = sz * 0.90
                for st in raw_strokes:
                    pts = [(cur_x + p[0] * box, top_y + p[1] * box) for p in st]
                    t = _add_stroke(pts, t, stroke_w * 0.94, out, use_color, rng, speed)
                cur_x += sz * 0.96
                t += rng.uniform(0.035, 0.065) / speed
            else:
                adv, raw_strokes = get_math_glyph(ch, rng)
                top_y = baseline_y - sz * 0.88
                for st in raw_strokes:
                    pts = [(cur_x + p[0] * sz, top_y + p[1] * sz) for p in st]
                    t = _add_stroke(pts, t, stroke_w, out, use_color, rng, speed)
                cur_x += adv * sz
                if ch in "，。、；：,.":
                    t += rng.uniform(0.14, 0.24) / speed
                else:
                    t += rng.uniform(0.022, 0.048) / speed
        return t


class Row(Node):
    """Horizontal concatenation of nodes aligned on a common baseline."""
    def __init__(self, items: List[Node], gap: float = 0.0):
        self.items = items
        self.gap = gap

    def measure(self, size: float) -> Tuple[float, float, float]:
        w = 0.0
        asc = size * 0.80
        desc = size * 0.20
        for i, item in enumerate(self.items):
            iw, ia, id_ = item.measure(size)
            w += iw + (self.gap * size if i > 0 else 0.0)
            asc = max(asc, ia)
            desc = max(desc, id_)
        return (w, asc, desc)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        cur_x = x
        for i, item in enumerate(self.items):
            if i > 0:
                cur_x += self.gap * size
            iw, _, _ = item.measure(size)
            t = item.emit(cur_x, baseline_y, size, t, rng, out, color, speed)
            cur_x += iw
        return t


class Space(Node):
    def __init__(self, em: float = 0.35):
        self.em = em

    def measure(self, size: float):
        return (self.em * size, 0.0, 0.0)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        return t + 0.03 / speed


class Sup(Node):
    """Base with superscript (e.g. 2^n)."""
    def __init__(self, base: Node, sup: Node):
        self.base = base
        self.sup = sup

    def measure(self, size: float):
        bw, ba, bd = self.base.measure(size)
        sw, sa, sd = self.sup.measure(size * 0.64)
        return (bw + sw + size * 0.02, max(ba, size * 0.50 + sa), bd)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        bw, _, _ = self.base.measure(size)
        t = self.base.emit(x, baseline_y, size, t, rng, out, color, speed)
        t = self.sup.emit(x + bw + size * 0.02, baseline_y - size * 0.44, size * 0.64, t, rng, out, color, speed)
        return t


class Lim(Node):
    """lim with subscript directly underneath (e.g. lim_{x->0})."""
    def __init__(self, sub: Node):
        self.lim_node = Text("lim")
        self.sub = sub

    def measure(self, size: float):
        lw, la, ld = self.lim_node.measure(size)
        sw, sa, sd = self.sub.measure(size * 0.62)
        w = max(lw, sw) + size * 0.14
        return (w, la, max(ld, size * 0.14 + sa + sd))

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        lw, _, _ = self.lim_node.measure(size)
        sw, sa, _ = self.sub.measure(size * 0.62)
        w = max(lw, sw) + size * 0.14
        lx = x + (w - lw) * 0.5
        sx = x + (w - sw) * 0.5
        t = self.lim_node.emit(lx, baseline_y, size, t, rng, out, color, speed)
        t = self.sub.emit(sx, baseline_y + sa + size * 0.12, size * 0.62, t, rng, out, color, speed)
        return t


class Frac(Node):
    """Handwritten vertical fraction: numerator -> horizontal bar -> denominator."""
    def __init__(self, num: Node, den: Node, scale: float = 0.84):
        self.num = num
        self.den = den
        self.scale = scale

    def measure(self, size: float):
        csz = size * self.scale
        nw, na, nd = self.num.measure(csz)
        dw, da, dd = self.den.measure(csz)
        bar_w = max(nw, dw) + size * 0.24
        mid_up = size * 0.34  # fraction bar sits ~0.34*size above baseline
        asc = mid_up + size * 0.16 + nd + na
        desc = max(size * 0.20, da + dd + size * 0.16 - mid_up)
        return (bar_w + size * 0.12, asc, desc)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        csz = size * self.scale
        nw, na, nd = self.num.measure(csz)
        dw, da, dd = self.den.measure(csz)
        bar_w = max(nw, dw) + size * 0.24
        bar_x0 = x + size * 0.06
        bar_x1 = bar_x0 + bar_w
        bar_y = baseline_y - size * 0.34

        # 1. Numerator
        num_x = bar_x0 + (bar_w - nw) * 0.5
        num_base = bar_y - size * 0.14 - nd
        t = self.num.emit(num_x, num_base, csz, t, rng, out, color, speed)

        # 2. Fraction bar (slight natural hand arch/wobble)
        mid_x = 0.5 * (bar_x0 + bar_x1)
        bar_pts = catmull_rom_chain([
            (bar_x0, bar_y + rng.uniform(-1.0, 1.0)),
            (mid_x, bar_y + rng.uniform(-1.2, 0.8)),
            (bar_x1, bar_y + rng.uniform(-1.0, 1.2)),
        ], samples_per_seg=8)
        t = _add_stroke(bar_pts, t, max(2.2, size * 0.068), out, color, rng, speed)

        # 3. Denominator
        den_x = bar_x0 + (bar_w - dw) * 0.5
        den_base = bar_y + size * 0.14 + da
        t = self.den.emit(den_x, den_base, csz, t, rng, out, color, speed)
        return t


class BigParen(Node):
    """Auto-height parentheses around a compound node (like a fraction)."""
    def __init__(self, inner: Node):
        self.inner = inner

    def measure(self, size: float):
        iw, ia, id_ = self.inner.measure(size)
        pw = size * 0.34
        return (iw + pw * 2, ia + size * 0.06, id_ + size * 0.06)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        iw, ia, id_ = self.inner.measure(size)
        pw = size * 0.34
        y_top = baseline_y - ia - size * 0.04
        y_bot = baseline_y + id_ + size * 0.04
        h = y_bot - y_top
        w = max(2.2, size * 0.068)

        lp = catmull_rom_chain([
            (x + pw * 0.78, y_top),
            (x + pw * 0.32, y_top + h * 0.32),
            (x + pw * 0.30, y_top + h * 0.68),
            (x + pw * 0.76, y_bot),
        ], samples_per_seg=8)
        t = _add_stroke(lp, t, w, out, color, rng, speed)

        t = self.inner.emit(x + pw, baseline_y, size, t, rng, out, color, speed)

        rx = x + pw + iw
        rp = catmull_rom_chain([
            (rx + pw * 0.22, y_top),
            (rx + pw * 0.68, y_top + h * 0.32),
            (rx + pw * 0.66, y_top + h * 0.68),
            (rx + pw * 0.20, y_bot),
        ], samples_per_seg=8)
        t = _add_stroke(rp, t, w, out, color, rng, speed)
        return t


def build_underline_strokes(
    x0: float, x1: float, y: float, t: float, rng: random.Random,
    out: List[TimedStroke], color: Tuple[int, int, int] = INK_RED, double: bool = False, speed: float = 1.0
) -> float:
    mid = 0.5 * (x0 + x1)
    pts1 = catmull_rom_chain([
        (x0, y + rng.uniform(-1.0, 1.0)),
        (mid, y + rng.uniform(-1.5, 0.8)),
        (x1, y + rng.uniform(-1.2, 1.0)),
    ], samples_per_seg=10)
    t = _add_stroke(pts1, t, 3.0, out, color, rng, speed)
    if double:
        y2 = y + 8.0
        pts2 = catmull_rom_chain([
            (x0 + 4, y2 + rng.uniform(-0.8, 1.0)),
            (mid, y2 + rng.uniform(-1.2, 0.8)),
            (x1 - 2, y2 + rng.uniform(-1.0, 1.2)),
        ], samples_per_seg=10)
        t = _add_stroke(pts2, t, 2.6, out, color, rng, speed)
    return t
