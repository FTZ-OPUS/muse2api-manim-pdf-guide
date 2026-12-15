"""High-resolution handwritten exam-sheet video renderer (1920x1080 @ 30fps)."""
import math
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from layout_engine import TimedStroke, INK_BLUE_BLACK

FFMPEG_BIN = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FONT_SONG = (
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"
    if os.path.exists("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc")
    else "/System/Library/Fonts/Supplemental/Songti.ttc"
)
FONT_TIMES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    else "/System/Library/Fonts/Supplemental/Times New Roman.ttf"
)
FONT_TIMES_IT = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
    else "/System/Library/Fonts/Supplemental/Times New Roman Italic.ttf"
)
FONT_TIMES_B = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    if os.path.exists("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    else "/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf"
)


def render_problem_header_on_canvas(canvas: np.ndarray, text: str, x: float = 292.0, y: float = 152.0, max_w: float = 1300.0) -> float:
    """Render the problem statement with full LaTeX math (fractions, limits, integrals) statically onto the header."""
    import random
    from latex_parser import parse_mixed_line
    from hanzi_strokes import prefetch_hanzi
    if not text or not text.strip():
        return 224.0
    prefetch_hanzi(text)
    sz = 34.0
    rows = parse_mixed_line(text.strip(), max_w, sz)
    rng = random.Random(7)
    header_strokes = []
    cur_y = y
    ink_dark = (34, 38, 46)
    for r_idx, row_node in enumerate(rows[:3]):
        rw, asc, desc = row_node.measure(sz)
        if r_idx > 0:
            cur_y += max(56.0, asc + 16.0)
        elif asc > sz * 1.1:
            cur_y += (asc - sz * 1.0)
        row_node.emit(x, cur_y, sz, 0.0, rng, header_strokes, ink_dark, speed=1.0)
        cur_y += max(22.0, desc + 14.0)
    for st in header_strokes:
        _draw_stroke_span(canvas, st, 0.0, 1.0)
    sep_y = max(224.0, cur_y + 12.0)
    y_int = int(round(sep_y))
    if 0 <= y_int < canvas.shape[0] - 2:
        canvas[y_int:y_int+2, 276:1622] = (224.0, 228.0, 234.0)
    return sep_y


def draw_simple_printed_problem(draw, x: int, y: int, text: str) -> None:
    """No-op placeholder; problem is rendered with full LaTeX via render_problem_header_on_canvas."""
    return None



def _create_exam_sheet_bg(width: int, height: int, header_title: str, problem_drawer=None) -> np.ndarray:
    """Create a realistic Chinese exam answer sheet background (RGB float32 in 0..255)."""
    # Base warm-white paper with subtle fine grain
    rng = np.random.default_rng(2026)
    bg = np.empty((height, width, 3), dtype=np.float32)
    bg[:, :, 0] = 252.5
    bg[:, :, 1] = 252.5
    bg[:, :, 2] = 251.0
    grain = rng.normal(0.0, 1.35, size=(height, width, 1)).astype(np.float32)
    bg = np.clip(bg + grain, 0, 255)

    img = Image.fromarray(bg.astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img)

    # Subtle outer margins (light desk/adjacent sheet tint)
    draw.rectangle([0, 0, 145, height], fill=(246, 246, 247))
    draw.rectangle([1735, 0, width, height], fill=(248, 248, 249))

    # Left double crimson/rose exam answer-sheet vertical guide lines (matching reference!)
    draw.line([(165, 0), (165, height)], fill=(215, 165, 175), width=2)
    draw.line([(210, 0), (210, height)], fill=(196, 118, 132), width=2)

    # Main answer box borders (left + right dark-gray exam frame)
    box_l, box_r = 248, 1650
    draw.line([(box_l, 38), (box_l, height - 30)], fill=(96, 102, 110), width=2)
    draw.line([(box_r, 38), (box_r, height - 30)], fill=(96, 102, 110), width=2)
    draw.line([(box_l, 38), (box_r, 38)], fill=(96, 102, 110), width=2)

    # Outer right answer-sheet guide line + subtle peek of next question column
    draw.line([(1680, 0), (1680, height)], fill=(175, 180, 186), width=2)
    draw.line([(1740, 38), (1740, height - 30)], fill=(165, 170, 176), width=2)
    draw.line([(1740, 38), (width, 38)], fill=(165, 170, 176), width=2)

    try:
        f_next = ImageFont.truetype(FONT_TIMES_B, 28)
        f_next_cn = ImageFont.truetype(FONT_SONG, 26)
        draw.text((1768, 420), "1.1.2", fill=(60, 64, 70), font=f_next)
        draw.text((1845, 422), "(15分)", fill=(120, 124, 130), font=f_next_cn)
        draw.line([(1740, 390), (width, 390)], fill=(195, 200, 206), width=1)
    except Exception:
        pass

    # Printed exam header inside the main answer box
    try:
        f_title = ImageFont.truetype(FONT_SONG, 32)
        draw.text((box_l + 44, 62), header_title, fill=(38, 42, 48), font=f_title)
    except Exception:
        pass

    if problem_drawer is not None:
        problem_drawer(draw, box_l + 44, 118)

    # Separator is drawn dynamically after problem text

    return np.asarray(img, dtype=np.float32)


def _stamp_disc(
    canvas: np.ndarray,
    cx: float,
    cy: float,
    radius: float,
    color: Tuple[int, int, int],
    alpha: float,
) -> None:
    """Anti-aliased soft circular ink stamp on float32 RGB canvas."""
    h, w, _ = canvas.shape
    r_pad = radius + 1.1
    x0 = max(0, int(math.floor(cx - r_pad)))
    x1 = min(w - 1, int(math.ceil(cx + r_pad)))
    y0 = max(0, int(math.floor(cy - r_pad)))
    y1 = min(h - 1, int(math.ceil(cy + r_pad)))
    if x1 < x0 or y1 < y0:
        return

    xs = np.arange(x0, x1 + 1, dtype=np.float32) - cx
    ys = np.arange(y0, y1 + 1, dtype=np.float32) - cy
    dist = np.sqrt(xs[None, :] ** 2 + ys[:, None] ** 2)
    cov = np.clip((radius + 0.55 - dist) / 1.1, 0.0, 1.0) * alpha
    if cov.max() <= 0.0:
        return

    patch = canvas[y0 : y1 + 1, x0 : x1 + 1]
    c = np.array(color, dtype=np.float32)[None, None, :]
    # Darken/blend realistically like liquid ink on paper
    inv = 1.0 - cov[:, :, None]
    canvas[y0 : y1 + 1, x0 : x1 + 1] = patch * inv + c * cov[:, :, None]


def _ease_stroke(u: float) -> float:
    """Natural human pen acceleration (slower start/end, brisk middle)."""
    u = max(0.0, min(1.0, u))
    return 0.5 - 0.5 * math.cos(math.pi * u) if u < 0.15 or u > 0.85 else u * 0.85 + 0.075 + 0.075 * math.sin(math.pi * (u - 0.5))


def _sample_polyline(pts: List[Tuple[float, float]], frac: float) -> Tuple[float, float]:
    """Sample point at arc-length fraction frac in [0, 1]."""
    if len(pts) == 1:
        return pts[0]
    segs = []
    total = 0.0
    for i in range(1, len(pts)):
        d = math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        segs.append(d)
        total += d
    if total <= 1e-6:
        return pts[-1]
    target = max(0.0, min(1.0, frac)) * total
    acc = 0.0
    for i, d in enumerate(segs):
        if acc + d >= target or i == len(segs) - 1:
            local = (target - acc) / max(d, 1e-6)
            local = max(0.0, min(1.0, local))
            return (
                pts[i][0] + (pts[i + 1][0] - pts[i][0]) * local,
                pts[i][1] + (pts[i + 1][1] - pts[i][1]) * local,
            )
        acc += d
    return pts[-1]


def _draw_stroke_span(
    canvas: np.ndarray,
    st: TimedStroke,
    u0: float,
    u1: float,
) -> Tuple[float, float]:
    """Stamp ink along stroke st from progress u0 to u1 (both in [0, 1])."""
    pts = st.points
    # Estimate arc length for step count
    total_len = sum(
        math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
        for i in range(1, len(pts))
    )
    span_px = max(1.0, total_len * max(0.0, u1 - u0))
    steps = max(2, int(math.ceil(span_px / 0.85)))
    last_pt = _sample_polyline(pts, u0)

    r0, g0, b0 = st.color
    for k in range(1, steps + 1):
        u = u0 + (u1 - u0) * (k / steps)
        pt = _sample_polyline(pts, u)
        # Pressure profile: slightly heavier press at start & end, slightly lighter fast middle
        if u < 0.14:
            pressure = 1.06 - 0.14 * (u / 0.14)
        elif u > 0.86:
            pressure = 0.92 + 0.12 * ((u - 0.86) / 0.14)
        else:
            pressure = 0.92 + 0.04 * math.sin(u * math.pi * 3.0)
        rad = (st.width * 0.5) * pressure
        # Slight ink pooling darker at start/end
        dark_shift = -8 if (u < 0.12 or u > 0.88) else 4
        col = (
            max(0, min(255, r0 + dark_shift)),
            max(0, min(255, g0 + dark_shift)),
            max(0, min(255, b0 + dark_shift)),
        )
        _stamp_disc(canvas, pt[0], pt[1], rad, col, alpha=0.62)
        last_pt = pt
    return last_pt


def render_handwriting_video(
    strokes: List[TimedStroke],
    out_mp4: str,
    header_title: str,
    problem_drawer=None,
    problem_text: str = "",
    fps: int = 24,
    tail_hold: float = 2.4,
    viewport_w: int = 1920,
    viewport_h: int = 1080,
    silent: bool = True,
    progress_cb: Optional[Callable[[int], None]] = None,
) -> str:
    """Render all timed strokes into an HD 1080p MP4 (silent by default)."""
    max_y = max((p[1] for st in strokes for p in st.points), default=900.0)
    page_h = max(viewport_h, int(math.ceil(max_y + 260)))
    total_dur = (max((st.t1 for st in strokes), default=5.0)) + tail_hold
    n_frames = int(math.ceil(total_dur * fps))

    # 1. Build exam answer-sheet background canvas
    canvas = _create_exam_sheet_bg(viewport_w, page_h, header_title, problem_drawer)
    if problem_text:
        sep_y = render_problem_header_on_canvas(canvas, problem_text)
        if sep_y > 235.0:
            dy_shift = sep_y - 224.0
            for st in strokes:
                st.points = [(px, py + dy_shift) for (px, py) in st.points]
    drawn_u = [0.0] * len(strokes)

    # 2. Launch ffmpeg pipe (silent video, fast preset for 2-core server)
    cmd = [
        FFMPEG_BIN, "-y",
        "-f", "rawvideo",
        "-vcodec", "rawvideo",
        "-s", f"{viewport_w}x{viewport_h}",
        "-pix_fmt", "rgb24",
        "-r", str(fps),
        "-i", "-",
        "-an",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "20",
        "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        out_mp4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    cam_y = 0.0
    target_cam = 0.0
    max_cam_y = float(max(0, page_h - viewport_h))
    active_y = 260.0
    last_pct = -1

    for f_idx in range(n_frames):
        t = f_idx / fps
        for idx, st in enumerate(strokes):
            if drawn_u[idx] >= 1.0:
                continue
            if t < st.t0:
                continue
            raw_u = 1.0 if t >= st.t1 else (t - st.t0) / max(st.t1 - st.t0, 1e-6)
            eased_u = 0.35 * raw_u + 0.65 * (0.5 - 0.5 * math.cos(math.pi * raw_u))
            u_new = min(1.0, max(drawn_u[idx], eased_u))
            if u_new > drawn_u[idx] + 1e-4:
                pt = _draw_stroke_span(canvas, st, drawn_u[idx], u_new)
                drawn_u[idx] = u_new
                active_y = pt[1]

        # Human-like deadzone camera: stay rock-steady while writing/drawing inside
        # the comfortable middle band; glide smoothly downward when approaching bottom,
        # and only pan slowly upward if pen actually goes near the top edge.
        if active_y > target_cam + viewport_h * 0.72:
            target_cam = min(max_cam_y, active_y - viewport_h * 0.64)
        elif active_y < target_cam + viewport_h * 0.16:
            target_cam = max(0.0, active_y - viewport_h * 0.28)
        diff = target_cam - cam_y
        if abs(diff) > 0.25:
            step = diff * (0.055 if diff > 0 else 0.038)
            max_step = 10.0 if diff > 0 else 6.5
            step = max(-max_step, min(max_step, step))
            cam_y += step
        y0 = int(round(cam_y))
        y0 = max(0, min(page_h - viewport_h, y0))

        frame = np.clip(canvas[y0 : y0 + viewport_h, 0:viewport_w], 0, 255).astype(np.uint8)
        proc.stdin.write(frame.tobytes())

        if progress_cb:
            pct = int((f_idx + 1) * 100 / max(n_frames, 1))
            if pct >= last_pct + 5 or pct == 100:
                last_pct = pct
                progress_cb(pct)

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore")
    ret = proc.wait()
    if ret != 0:
        raise RuntimeError(f"ffmpeg failed ({ret}): {err[-500:]}")
    return out_mp4
