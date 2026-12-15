"""Fetch, cache, and humanize real Chinese character stroke-order paths."""
import json
import math
import os
import random
import subprocess
import urllib.parse
from pathlib import Path
from typing import List, Tuple

Point = Tuple[float, float]
Stroke = List[Point]

_default_cache = Path("/var/lib/bear-works/hanzi_cache") if Path("/var/lib/bear-works").exists() else (Path(__file__).parent / "cache" / "hanzi")
CACHE_DIR = Path(os.environ.get("HANZI_CACHE_DIR", str(_default_cache)))
CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _fetch_hanzi_json(char: str) -> dict:
    cache_file = CACHE_DIR / f"{ord(char):x}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text(encoding="utf-8"))
    enc = urllib.parse.quote(char)
    urls = [
        f"https://cdn.jsdelivr.net/npm/hanzi-writer-data@2.0/{enc}.json",
        f"https://unpkg.com/hanzi-writer-data@2.0/{enc}.json",
    ]
    last_err = ""
    for attempt in range(3):
        url = urls[attempt % len(urls)]
        res = subprocess.run(
            ["curl", "-sL", "--fail", "--max-time", "12", url],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip().startswith("{"):
            data = json.loads(res.stdout)
            cache_file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            return data
        last_err = res.stderr
    raise RuntimeError(f"Failed to fetch stroke data for '{char}': {last_err}")


def catmull_rom_chain(pts: Stroke, samples_per_seg: int = 8) -> Stroke:
    """Smooth a polyline with centripetal Catmull-Rom interpolation."""
    if len(pts) <= 1:
        return list(pts)
    if len(pts) == 2:
        p0, p1 = pts
        return [
            (p0[0] + (p1[0] - p0[0]) * i / samples_per_seg,
             p0[1] + (p1[1] - p0[1]) * i / samples_per_seg)
            for i in range(samples_per_seg + 1)
        ]
    ext = [pts[0]] + list(pts) + [pts[-1]]
    out: Stroke = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * (
                (2 * p1[0])
                + (-p0[0] + p2[0]) * t
                + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3
            )
            y = 0.5 * (
                (2 * p1[1])
                + (-p0[1] + p2[1]) * t
                + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3
            )
            out.append((x, y))
    out.append(pts[-1])
    return out


def get_hanzi_strokes(char: str, rng: random.Random) -> List[Stroke]:
    """Return normalized [0..1] x [0..1] (y-down) strokes with subtle humanization."""
    data = _fetch_hanzi_json(char)
    medians = data.get("medians", [])
    if not medians:
        return []

    # Hanzi-writer coordinate system: x in [0, 1024], y in [-124, 900] (y-up)
    # Normalize to [0, 1] x [0, 1] (y-down), with slight natural handwriting slant
    slant = rng.uniform(-0.055, -0.02)  # slight rightward slant at top
    sx = rng.uniform(0.95, 1.03)
    sy = rng.uniform(0.94, 1.02)
    dx_off = rng.uniform(-0.02, 0.02)
    dy_off = rng.uniform(-0.02, 0.02)

    strokes: List[Stroke] = []
    for raw in medians:
        pts: Stroke = []
        for px, py in raw:
            nx = px / 1024.0
            ny = (900.0 - py) / 1024.0
            # Center around (0.5, 0.5), apply slight slant + scale + micro-jitter
            cx = (nx - 0.5) * sx + slant * (ny - 0.5) + 0.5 + dx_off
            cy = (ny - 0.5) * sy + 0.5 + dy_off
            cx += rng.uniform(-0.010, 0.010)
            cy += rng.uniform(-0.010, 0.010)
            pts.append((cx, cy))
        if len(pts) == 1:
            # Tiny dot stroke
            x0, y0 = pts[0]
            pts = [(x0 - 0.012, y0 - 0.012), (x0 + 0.018, y0 + 0.018)]
        strokes.append(catmull_rom_chain(pts, samples_per_seg=6))
    return strokes


def prefetch_hanzi(text: str) -> None:
    """Prefetch all CJK characters in text."""
    seen = set()
    for ch in text:
        if "\u4e00" <= ch <= "\u9fff" and ch not in seen:
            seen.add(ch)
            _fetch_hanzi_json(ch)
