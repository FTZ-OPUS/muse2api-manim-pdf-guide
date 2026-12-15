"""Recursive-descent LaTeX-to-handwriting AST parser + auto line wrapping."""
import re
from typing import List, Tuple

from layout_engine import (
    Node, Text, Row, Space, Sup, Lim, Frac, BigParen,
    TimedStroke, INK_BLUE_BLACK, _add_stroke, catmull_rom_chain,
)


class Sub(Node):
    """Base with subscript (e.g. a_n, x_0)."""
    def __init__(self, base: Node, sub: Node):
        self.base = base
        self.sub = sub

    def measure(self, size: float):
        bw, ba, bd = self.base.measure(size)
        sw, sa, sd = self.sub.measure(size * 0.62)
        return (bw + sw + size * 0.02, ba, max(bd, size * 0.24 + sd))

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        bw, _, _ = self.base.measure(size)
        t = self.base.emit(x, baseline_y, size, t, rng, out, color, speed)
        t = self.sub.emit(x + bw + size * 0.02, baseline_y + size * 0.24, size * 0.62, t, rng, out, color, speed)
        return t


class SubSup(Node):
    """Base with both subscript and superscript (e.g. a_k^2, \\int_0^1, \\sum_{k=1}^n)."""
    def __init__(self, base: Node, sub: Node, sup: Node):
        self.base = base
        self.sub = sub
        self.sup = sup

    def measure(self, size: float):
        bw, ba, bd = self.base.measure(size)
        sw1, sa1, sd1 = self.sub.measure(size * 0.60)
        sw2, sa2, sd2 = self.sup.measure(size * 0.60)
        return (bw + max(sw1, sw2) + size * 0.04, max(ba, size * 0.50 + sa2), max(bd, size * 0.28 + sd1))

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        bw, _, _ = self.base.measure(size)
        t = self.base.emit(x, baseline_y, size, t, rng, out, color, speed)
        t = self.sub.emit(x + bw + size * 0.03, baseline_y + size * 0.26, size * 0.60, t, rng, out, color, speed)
        t = self.sup.emit(x + bw + size * 0.03, baseline_y - size * 0.44, size * 0.60, t, rng, out, color, speed)
        return t


class Sqrt(Node):
    """Handwritten square root radical around an inner node."""
    def __init__(self, inner: Node):
        self.inner = inner

    def measure(self, size: float):
        iw, ia, id_ = self.inner.measure(size)
        rw = size * 0.52
        return (rw + iw + size * 0.14, ia + size * 0.18, id_)

    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        iw, ia, id_ = self.inner.measure(size)
        rw = size * 0.52
        y_top = baseline_y - ia - size * 0.14
        y_bot = baseline_y + min(id_, size * 0.12)
        y_mid = y_bot - (y_bot - y_top) * 0.42
        rad_pts = catmull_rom_chain([
            (x + rw * 0.08, y_mid),
            (x + rw * 0.26, y_mid - size * 0.06),
            (x + rw * 0.46, y_bot),
            (x + rw * 0.88, y_top),
            (x + rw + iw + size * 0.10, y_top + rng.uniform(-1.0, 1.0)),
        ], samples_per_seg=8)
        t = _add_stroke(rad_pts, t, max(2.4, size * 0.072), out, color, rng, speed)
        t = self.inner.emit(x + rw, baseline_y, size, t, rng, out, color, speed)
        return t


# LaTeX command -> handwritten Unicode/text symbol mapping
CMD_MAP = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε",
    "varepsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "pi": "π",
    "sigma": "σ", "phi": "φ", "varphi": "φ", "omega": "ω", "xi": "ξ", "eta": "η", "zeta": "ζ", "rho": "ρ", "tau": "τ", "psi": "ψ", "chi": "χ", "nu": "ν", "kappa": "κ",
    "Delta": "Δ", "Sigma": "Σ", "Omega": "Ω",
    "neq": "≠", "ne": "≠", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥",
    "to": "→", "rightarrow": "→", "Rightarrow": "⇒", "implies": "⇒",
    "iff": "⇔", "Leftrightarrow": "⇔",
    "infty": "∞", "pm": "±", "cdot": "·", "cdots": "…", "dots": "…", "ldots": "…",
    "times": "×", "because": "∵", "therefore": "∴",
    "in": "∈", "subset": "⊂", "subseteq": "⊂", "cup": "∪", "cap": "∩",
    "forall": "∀", "exists": "∃", "partial": "∂", "int": "∫", "sum": "∑",
    "sin": "sin", "cos": "cos", "tan": "tan", "cot": "cot", "sec": "sec", "csc": "csc",
    "arcsin": "arcsin", "arccos": "arccos", "arctan": "arctan",
    "ln": "ln", "log": "log", "exp": "exp", "max": "max", "min": "min",
    "sup": "sup", "inf": "inf", "det": "det", "rank": "rank", "tr": "tr",
    "quad": "  ", "qquad": "   ", ",": " ", ";": " ", " ": " ",
    "{": "{", "}": "}", "|": "|",
}

STRIP_CMDS = {"left", "right", "displaystyle", "textstyle", "mathrm", "text", "mathbf", "boldsymbol", "mathbb", "mathcal", "operatorname", "big", "Big", "bigg", "Bigg"}


class _Parser:
    def __init__(self, s: str):
        self.s = s
        self.i = 0
        self.n = len(s)

    def _skip_ws(self):
        while self.i < self.n and self.s[self.i] in " \t\n\r":
            self.i += 1

    def parse_seq(self, stop_ch: str = "") -> Node:
        items: List[Node] = []
        while self.i < self.n:
            ch = self.s[self.i]
            if stop_ch and ch == stop_ch:
                self.i += 1
                break
            if ch in " \t\n\r":
                self.i += 1
                continue
            atom = self._parse_atom()
            if atom is None:
                continue
            # Check for trailing _ and ^
            sub_node = None
            sup_node = None
            while True:
                self._skip_ws()
                if self.i < self.n and self.s[self.i] == "_" and sub_node is None:
                    self.i += 1
                    sub_node = self._parse_arg()
                elif self.i < self.n and self.s[self.i] == "^" and sup_node is None:
                    self.i += 1
                    sup_node = self._parse_arg()
                else:
                    break
            if isinstance(atom, _LimToken):
                node = Lim(sub_node if sub_node else Text(""))
            elif sub_node is not None and sup_node is not None:
                node = SubSup(atom, sub_node, sup_node)
            elif sub_node is not None:
                node = Sub(atom, sub_node)
            elif sup_node is not None:
                node = Sup(atom, sup_node)
            else:
                node = atom
            items.append(node)
        if not items:
            return Text("")
        if len(items) == 1:
            return items[0]
        return Row(items)

    def _parse_arg(self) -> Node:
        self._skip_ws()
        if self.i >= self.n:
            return Text("")
        if self.s[self.i] == "{":
            self.i += 1
            return self.parse_seq(stop_ch="}")
        atom = self._parse_atom()
        return atom if atom is not None else Text("")

    def _parse_atom(self) -> Node:
        if self.i >= self.n:
            return None
        ch = self.s[self.i]
        if ch == "{":
            self.i += 1
            return self.parse_seq(stop_ch="}")
        if ch == "\\":
            self.i += 1
            if self.i >= self.n:
                return None
            if not self.s[self.i].isalpha():
                sym = self.s[self.i]
                self.i += 1
                mapped = CMD_MAP.get(sym, sym)
                return Text(mapped)
            j = self.i
            while j < self.n and self.s[j].isalpha():
                j += 1
            cmd = self.s[self.i:j]
            self.i = j
            if cmd in ("frac", "dfrac", "tfrac"):
                num = self._parse_arg()
                den = self._parse_arg()
                return Frac(num, den)
            if cmd == "sqrt":
                # skip optional [n]
                self._skip_ws()
                if self.i < self.n and self.s[self.i] == "[":
                    end_b = self.s.find("]", self.i)
                    if end_b != -1:
                        self.i = end_b + 1
                inner = self._parse_arg()
                return Sqrt(inner)
            if cmd == "lim":
                return _LimToken()
            if cmd in STRIP_CMDS:
                if cmd in ("mathrm", "text", "mathbf", "boldsymbol", "mathbb", "mathcal", "operatorname"):
                    return self._parse_arg()
                return None
            if cmd in CMD_MAP:
                txt = CMD_MAP[cmd]
                if cmd in ("sin", "cos", "tan", "cot", "ln", "log", "exp", "max", "min", "sup", "inf", "det"):
                    return Row([Text(txt), Space(0.10)])
                if cmd in ("=", "neq", "ne", "leq", "le", "geq", "ge", "to", "rightarrow", "Rightarrow", "iff", "pm", "times", "cdot", "cdots"):
                    return Row([Space(0.12), Text(txt), Space(0.12)])
                return Text(txt)
            # Unknown command: render letters cleanly
            return Text(cmd)
        if ch in "=+<>":
            self.i += 1
            return Row([Space(0.12), Text(ch), Space(0.12)])
        self.i += 1
        return Text(ch)


class _LimToken(Node):
    def measure(self, size: float):
        return Text("lim").measure(size)
    def emit(self, x, baseline_y, size, t, rng, out, color=INK_BLUE_BLACK, speed=1.0):
        return Text("lim").emit(x, baseline_y, size, t, rng, out, color, speed)


def parse_math_latex(expr: str) -> Node:
    """Parse a LaTeX math expression into a handwritten Node tree."""
    expr = expr.strip()
    if expr.startswith("$$") and expr.endswith("$$"):
        expr = expr[2:-2].strip()
    elif expr.startswith("$") and expr.endswith("$"):
        expr = expr[1:-1].strip()
    return _Parser(expr).parse_seq()


def parse_mixed_line(line: str, max_width_px: float, size: float) -> List[Node]:
    """Parse a mixed Chinese + $LaTeX$ line and auto-wrap into rows fitting max_width_px."""
    # Split into plain text and $...$ math segments
    parts = re.split(r"(\$[^$]+\$)", line)
    tokens: List[Node] = []
    for p in parts:
        if not p:
            continue
        if p.startswith("$") and p.endswith("$") and len(p) >= 2:
            tokens.append(Row([Space(0.08), parse_math_latex(p[1:-1]), Space(0.08)]))
        else:
            # Break plain text char-by-char so wrapping works smoothly for CJK
            for ch in p:
                tokens.append(Text(ch))

    rows: List[Node] = []
    cur: List[Node] = []
    cur_w = 0.0
    for tok in tokens:
        tw, _, _ = tok.measure(size)
        if cur and cur_w + tw > max_width_px:
            rows.append(Row(cur))
            cur = [tok]
            cur_w = tw
        else:
            cur.append(tok)
            cur_w += tw
    if cur:
        rows.append(Row(cur))
    return rows
