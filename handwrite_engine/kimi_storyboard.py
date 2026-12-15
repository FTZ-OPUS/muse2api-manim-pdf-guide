"""Kimi-powered handwritten math storyboard generator + server rendering pipeline.

Teaches Kimi (workbuddy/kimi-k3.1-pro with qoder-cn/kmodel_latest fallback) to
convert any university math exercise (stem + reference solution) into a rigorous,
concise, exam-grade handwritten storyboard JSON, then renders a silent 1080p MP4.
"""
import json
import os
import random
import re
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional, Tuple

from hanzi_strokes import prefetch_hanzi
from layout_engine import (
    Node, Text, Row, Space, TimedStroke,
    INK_BLUE_BLACK, INK_RED, build_underline_strokes,
)
from latex_parser import parse_math_latex, parse_mixed_line
from renderer import render_handwriting_video, draw_simple_printed_problem
from sketch_strokes import emit_sketch

MAGPIE_BASE = os.environ.get("MAGPIE_BASE_URL", "http://127.0.0.1:3430").rstrip("/")
KIMI_URL = f"{MAGPIE_BASE}/v1/chat/completions"
KIMI_KEY = os.environ.get("MAGPIE_API_KEY", "sk-your-api-key")
KIMI_ROUTES = [
    (KIMI_URL, KIMI_KEY, os.environ.get("KIMI_PRIMARY_MODEL", "workbuddy/kimi-k3.1-pro")),
    (KIMI_URL, KIMI_KEY, os.environ.get("KIMI_FALLBACK_MODEL", "qoder-cn/kmodel_latest")),
]
KIMI_MODELS = ["workbuddy/kimi-k3.1-pro", "qoder-cn/kmodel_latest"]

SYSTEM_PROMPT = """你是一位顶尖大学数学名师，擅长在考研/高校考试答题卡上「逐笔手写、严谨规范地推导解题」。
现在你需要把一道数学题的题干与参考解析，转化为一份供「逐笔手写视频渲染引擎」直接执行的 JSON 分镜脚本。

【严格输出格式】只输出一个合法纯 JSON 对象（所有 LaTeX 反斜杠必须双写为 \\，字符串内禁止直接换行），结构如下：
{
  "header": "简短题目标题（如：高等数学 · 极限求解，不超过 24 字）",
  "problem": "简洁清晰的题干（纯中文 + 简单 $LaTeX$，尽量 1-2 行）",
  "lines": [
    {"kind": "text", "content": "解：", "speech": "我们来看这道题，下面开始一步步推导。"},
    {"kind": "text", "content": "说明文字与行内公式，行内公式用 $...$ 包裹。", "speech": "写这一行时老师同步讲的纯中文口播解说词"},
    {"kind": "display", "content": "单独成行的核心推导公式（不要写 $ 符号，直接写 LaTeX）", "speech": "写这个公式时老师同步讲的纯中文口播解说词"},
    {"kind": "final", "content": "最终结论公式（引擎会自动在末尾用红笔双下划线标出）", "speech": "由此我们就得到了最终结果。"}
  ]
}

【书写与数学规范（极其重要）】
1. **考试级严谨**：必须交代关键前提（如分母不为0、连续/可导条件、收敛性依据等），每一步推导准确无跳步、无错误。
2. **手写精炼度**：像老师在答题卡上真手写一样精炼，总行数控制在 **7 ~ 13 行**（视频约 45~85 秒最佳，不要啰嗦废话）。
3. **逐行同步口播（`speech` 字段，必填）**：
   - `lines` 中**每一项**（包括 `text`、`display`、`final`、`sketch`）都必须带一个 `"speech"` 字段，写老师在落笔写/画这一行时**边写边讲**的自然中文口播词（10~35 字）。
   - 所有数学公式必须转成自然中文口语（如 `x 平方`、`二分之三 x`、`n 趋于无穷`、`根号下 C 减 x 平方`），**绝对禁止出现反斜杠、美元符号或英文 LaTeX 代码**！
4. **公式兼容性**：只使用标准常见 LaTeX 命令：
   - 分式 `\\frac{a}{b}`，上下标 `x^2`、`a_n`、`2^n`，极限 `\\lim_{x\\to 0}`、`\\lim_{n\\to\\infty}`
   - 根号 `\\sqrt{...}`，积分 `\\int_a^b`，求和 `\\sum_{k=1}^n`
   - 希腊字母 `\\alpha,\\beta,\\gamma,\\delta,\\varepsilon,\\theta,\\lambda,\\mu,\\pi,\\sigma,\\phi,\\omega,\\Delta,\\Sigma,\\Omega`
   - 常见符号 `\\neq,\\leq,\\geq,\\pm,\\cdot,\\cdots,\\times,\\to,\\Rightarrow,\\Leftrightarrow,\\infty,\\because,\\therefore,\\in,\\subset,\\forall,\\exists,\\partial`
   - **禁止**使用复杂环境或生僻命令（如 `\\oint` 请改用 `\\int_L`，禁止 `\\begin{cases}`、`\\begin{matrix}`、`\\begin{aligned}`、`\\xrightarrow`、`\\overset`、`\\boxed`），如需分段或对齐，请拆成多条 `display` 行来写！
   - 每条 `text` 行尽量控制在 34 字以内，避免末尾标点单独换行。
4. **严禁在 `display`/`final` 里写 `\text{...}` 或长段中文**：中文说明一律放在 `text` 行，`display` 和 `final` 行只放简洁纯净的数学公式（不要写 `$`、不要写 `\text{}`）。
5. **数形结合手绘配图（可选，适合画图的题强烈推荐加 1 幅）**：
   如果题目涉及函数图像、几何区域、切线、积分面积、微分方程积分曲线、解析几何或复平面，可在合适步骤后插入 1 个 `{"kind": "sketch", ...}` 块：
   ```json
   {
     "kind": "sketch",
     "xlim": [-3, 3], "ylim": [-2.5, 2.5], "equal_aspect": true, "axes": true,
     "elements": [
       {"type": "arc", "cx": 0, "cy": 0, "r": 1.8, "a0": 5, "a1": 175, "color": "teal"},
       {"type": "curve", "points": [[-2, 4], [-1, 1], [0, 0], [1, 1], [2, 4]], "color": "ink"},
       {"type": "line", "x0": 0, "y0": 0, "x1": 1.2, "y1": 1.2, "color": "red", "dashed": true, "arrow": true},
       {"type": "hole", "x": 1.8, "y": 0, "color": "red"},
       {"type": "dot", "x": 1, "y": 1, "color": "red"},
       {"type": "label", "x": 1.2, "y": 1.5, "text": "y=x^2", "color": "teal"}
     ]
   }
   ```
   - `color` 可选 `"ink"`（蓝黑）、`"teal"`（墨绿）、`"red"`（红笔）；纯代数/抽象证明题不需要强行画图。
6. **单行 display 公式长度**：每条 `display` 公式尽量不要过长（不超过 55 个字符等效宽度），长连等式拆成两行，第二行以 `= ...` 开头。

【示例输出】
{
  "header": "例 1.1.1（极限求解）",
  "problem": "求 $\\\\lim_{x\\\\to 0}\\\\lim_{n\\\\to\\\\infty}\\\\cos\\\\frac{3x}{2}\\\\cdots\\\\cos\\\\frac{3x}{2^n}$",
  "lines": [
    {"kind": "text", "content": "解：", "speech": "我们来看这道双层极限题，关键是把连乘化简。"},
    {"kind": "text", "content": "当 $x \\\\neq 0$ 时，对充分大的正整数 $n$，有 $\\\\sin\\\\frac{3x}{2^n} \\\\neq 0$。", "speech": "当 x 不等于零时，对充分大的 n，正弦 二的n次方分之三x 不等于零。"},
    {"kind": "text", "content": "将分子分母同乘 $2^n\\\\sin\\\\frac{3x}{2^n}$，反复利用倍角公式 $\\\\sin 2\\\\alpha = 2\\\\sin\\\\alpha\\\\cos\\\\alpha$，得", "speech": "分子分母同乘 二的n次方 乘以这个正弦项，反复套用二倍角公式。"},
    {"kind": "display", "content": "\\\\cos\\\\frac{3x}{2}\\\\cos\\\\frac{3x}{2^2}\\\\cdots\\\\cos\\\\frac{3x}{2^n} = \\\\frac{\\\\sin 3x}{2^n\\\\sin\\\\frac{3x}{2^n}}.", "speech": "这样一长串余弦连乘，就化简成了 sin 三x 除以 二的n次方 乘 sin 二的n次方分之三x。"},
    {"kind": "text", "content": "令 $n\\\\to\\\\infty$，由重要极限 $\\\\lim_{u\\\\to 0}\\\\frac{\\\\sin u}{u} = 1$，得", "speech": "接下来令 n 趋于无穷，利用重要极限 u 分之 sin u 趋于一。"},
    {"kind": "display", "content": "\\\\lim_{n\\\\to\\\\infty}\\\\cos\\\\frac{3x}{2}\\\\cdots\\\\cos\\\\frac{3x}{2^n} = \\\\frac{\\\\sin 3x}{3x}.", "speech": "内层极限算出来就是 三x 分之 sin 三x。"},
    {"kind": "text", "content": "再令 $x\\\\to 0$，得", "speech": "最后再令 x 趋于零。"},
    {"kind": "final", "content": "\\\\lim_{x\\\\to 0}\\\\frac{\\\\sin 3x}{3x} = 1.", "speech": "再次用重要极限，就得到最终结果等于一。"}
  ]
}
"""


def _fix_latex_json_escapes(raw: str) -> str:
    """Fix single-escaped LaTeX commands in JSON strings before json.loads.
    Prevents \frac/\right/\times/\beta/\neq from being eaten as \f/\r/\t/\b/\n.
    """
    latex_cmd_pat = (
        r'(?<!\\)\\(?='
        r'frac|forall|flat|'
        r'right|rho|rangle|rceil|rfloor|rightarrow|Rightarrow|rm\b|'
        r'times|to\b|theta|tan|tau|text|tilde|therefore|triangle|top\b|'
        r'beta|bar|binom|big|Big|bigg|Bigg|bm\b|mathbf|boldsymbol|begin|bot|because|'
        r'neq|ne\b|nabla|nu\b|notin|not\b'
        r')'
    )
    raw = re.sub(latex_cmd_pat, r'\\\\', raw)
    raw = re.sub(r'(?<!\\)\\(?!["\\/bfnrtu])', r'\\\\', raw)
    return raw


def _restore_ctrl_chars(obj):
    """Safety net: if \x0c/\x0d/\x08/\x09 slipped into strings before a letter, restore as \f/\r/\b/\t."""
    if isinstance(obj, str):
        obj = re.sub(r'\x0c(?=[A-Za-z])', r'\\f', obj)
        obj = re.sub(r'\x0d(?=[A-Za-z])', r'\\r', obj)
        obj = re.sub(r'\x08(?=[A-Za-z])', r'\\b', obj)
        obj = re.sub(r'\x09(?=[A-Za-z])', r'\\t', obj)
        return obj
    if isinstance(obj, list):
        return [_restore_ctrl_chars(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _restore_ctrl_chars(v) for k, v in obj.items()}
    return obj


def _extract_json(raw: str) -> dict:
    raw = raw.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", raw, re.S)
    if m:
        raw = m.group(1)
    else:
        i = raw.find("{")
        j = raw.rfind("}")
        if i != -1 and j != -1 and j > i:
            raw = raw[i : j + 1]
    fixed = _fix_latex_json_escapes(raw)
    try:
        return _restore_ctrl_chars(json.loads(fixed, strict=False))
    except json.JSONDecodeError:
        return _restore_ctrl_chars(json.loads(raw, strict=False))


def call_kimi_storyboard(exercise_label: str, stem: str, reference_sol: str) -> dict:
    """Call Kimi (WorkBuddy primary, Qoder fallback) to generate handwritten storyboard JSON."""
    user_msg = (
        f"题目编号：{exercise_label}\n\n"
        f"【题目】\n{stem.strip()}\n\n"
        f"【参考解析】\n{(reference_sol or '暂无参考解析，请独立严谨求解并验算。').strip()[:3500]}\n\n"
        f"请严格按要求输出纯 JSON 分镜脚本。"
    )
    last_err = None
    for _url, _key, model in KIMI_ROUTES:
        payload = json.dumps({
            "model": model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_msg},
            ],
            "temperature": 0.2,
            "max_tokens": 2400,
            "reasoning_effort": "low",
            "stream": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            _url,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {_key}",
            },
        )
        try:
            chunks = []
            with urllib.request.urlopen(req, timeout=90) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="ignore").strip()
                    if not line.startswith("data:"):
                        continue
                    body = line[5:].strip()
                    if body == "[DONE]":
                        break
                    try:
                        obj = json.loads(body)
                        delta = (obj.get("choices") or [{}])[0].get("delta") or {}
                        c = delta.get("content")
                        if c:
                            chunks.append(c)
                    except Exception:
                        pass
            content = "".join(chunks)
            sb = _extract_json(content)
            if isinstance(sb, dict) and isinstance(sb.get("lines"), list) and len(sb["lines"]) >= 2:
                return sb
            last_err = ValueError("Kimi JSON missing valid lines")
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Kimi storyboard generation failed: {last_err}")


def build_strokes_from_storyboard(
    sb: dict,
    seed: int = 2026,
    line_audio_durs: Optional[List[float]] = None,
    return_timeline: bool = False,
):
    """Convert Kimi storyboard JSON into timed handwritten strokes.

    When `line_audio_durs` is provided (parallel to `sb['lines']`), each line's
    stroke timing is smoothly retimed to lock onto its voiceover duration so
    audio and handwriting stay strictly synchronized step-by-step.
    """
    header = str(sb.get("header") or "数学解题演示")[:40]
    problem = str(sb.get("problem") or "")
    lines = sb.get("lines") or []

    # Prefetch all CJK characters across all lines
    all_text = "".join(str(item.get("content", "")) for item in lines)
    prefetch_hanzi(all_text)

    rng = random.Random(seed)
    strokes: List[TimedStroke] = []
    timeline: List[dict] = []
    t = 0.45
    left_x = 300.0
    max_w = 1280.0
    speed = 1.18  # 0.9x gentle, unhurried human teacher pace

    y = 305.0
    for idx, item in enumerate(lines):
        kind = str(item.get("kind") or "text").lower()
        content = str(item.get("content") or "").strip()
        if kind != "sketch" and not content:
            continue

        line_strokes: List[TimedStroke] = []
        t_local = 0.0
        default_gap = rng.uniform(0.42, 0.58)

        if kind == "text":
            sz = 44.0 if content not in ("解：", "证明：", "解:", "证明:") else 48.0
            indent = 0.0 if content in ("解：", "证明：", "解:", "证明:") else 38.0
            wrapped_rows = parse_mixed_line(content, max_w - indent, sz)
            for row_node in wrapped_rows:
                rw, asc, desc = row_node.measure(sz)
                if asc > sz * 1.05:
                    y += (asc - sz * 0.95)
                t_local = row_node.emit(left_x + indent, y, sz, t_local, rng, line_strokes, INK_BLUE_BLACK, speed=speed)
                y += max(78.0, desc + sz * 1.15)

        elif kind == "sketch":
            t_local = emit_sketch(item, box_x=430.0, box_y=y - 10.0, box_w=920.0, box_h=500.0, t=t_local, rng=rng, out=line_strokes, speed=1.22)
            y += 535.0
            default_gap = 0.45

        elif kind in ("display", "final"):
            sz = 45.0 if kind == "final" else 43.0
            if "$" in content:
                rows = parse_mixed_line(content, max_w - 80, sz)
                node = rows[0] if rows else Text("")
            else:
                node = parse_math_latex(content)

            nw, asc, desc = node.measure(sz)
            if nw > max_w - 80:
                scale_fit = max(0.70, (max_w - 80) / nw)
                sz *= scale_fit
                nw, asc, desc = node.measure(sz)

            y += max(18.0, asc - sz * 0.72)
            dx = left_x + max(60.0, (max_w - nw) * 0.36)
            if content.startswith("="):
                dx = left_x + 360.0
            t_local = node.emit(dx, y, sz, t_local, rng, line_strokes, INK_BLUE_BLACK, speed=speed)

            if kind == "final":
                t_local += 0.18
                ul_x0 = max(dx, dx + nw - min(nw, 240.0))
                t_local = build_underline_strokes(ul_x0, dx + nw + 8, y + desc + 10, t_local, rng, line_strokes, INK_RED, double=True, speed=1.2)
            y += max(96.0, desc + sz * 1.32)
            default_gap = rng.uniform(0.50, 0.66)

        nat_dur = max((s.t1 for s in line_strokes), default=0.0)
        aud_dur = 0.0
        if line_audio_durs and idx < len(line_audio_durs) and line_audio_durs[idx] > 0.05:
            aud_dur = float(line_audio_durs[idx])

        line_start = t
        if aud_dur > 0.05 and nat_dur > 0.05:
            # Audio-driven retiming: keep handwriting speed natural (0.60x ~ 1.45x)
            # while locking step start & slot duration strictly to the voiceover.
            min_write = nat_dur * 0.60
            max_write = nat_dur * 1.45
            write_dur = max(min_write, min(max_write, aud_dur * 0.96))
            scale = write_dur / nat_dur
            for s in line_strokes:
                s.t0 = line_start + s.t0 * scale
                s.t1 = line_start + s.t1 * scale
            strokes.extend(line_strokes)
            slot_dur = max(write_dur, aud_dur) + rng.uniform(0.32, 0.44)
            t = line_start + slot_dur
            timeline.append({
                "idx": idx, "kind": kind, "start": line_start,
                "write_end": line_start + write_dur, "aud_end": line_start + aud_dur,
                "slot_end": t, "nat_dur": nat_dur, "write_dur": write_dur, "aud_dur": aud_dur,
            })
        else:
            for s in line_strokes:
                s.t0 = line_start + s.t0
                s.t1 = line_start + s.t1
            strokes.extend(line_strokes)
            slot_dur = max(nat_dur, aud_dur) + default_gap
            t = line_start + slot_dur
            timeline.append({
                "idx": idx, "kind": kind, "start": line_start,
                "write_end": line_start + nat_dur, "aud_end": line_start + aud_dur,
                "slot_end": t, "nat_dur": nat_dur, "write_dur": nat_dur, "aud_dur": aud_dur,
            })

    if return_timeline:
        return strokes, header, problem, timeline
    return strokes, header, problem


MINIMAX_SPEECH_URL = f"{MAGPIE_BASE}/v1/audio/speech"
MINIMAX_SPEECH_MODEL = "minimax-code/MiniMax-Speech"
VOICE_PRESETS = {
    "female": "female-shaonv",
    "male": "male-qn-qingse",
}
MINIMAX_SPEECH_VOICE = os.environ.get("MINIMAX_SPEECH_VOICE", VOICE_PRESETS["female"])


def _resolve_voice(voice: Optional[str]) -> str:
    if not voice:
        return MINIMAX_SPEECH_VOICE
    return VOICE_PRESETS.get(voice.strip().lower(), voice.strip())


def _tts_one_segment(text: str, out_mp3: str, speed: float = 0.98, voice: Optional[str] = None) -> float:
    """Synthesize one speech segment via MiniMax-Speech and return its duration in seconds."""
    import shutil, subprocess
    clean = re.sub(r"[\\$`*#]", "", (text or "")).strip()
    if not clean:
        return 0.0
    payload = json.dumps({
        "model": MINIMAX_SPEECH_MODEL,
        "input": clean,
        "voice": _resolve_voice(voice),
        "speed": speed,
    }).encode("utf-8")
    req = urllib.request.Request(
        MINIMAX_SPEECH_URL, data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KIMI_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        audio_bytes = resp.read()
    if len(audio_bytes) < 512:
        return 0.0
    with open(out_mp3, "wb") as f:
        f.write(audio_bytes)
    fp_probe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    pr = subprocess.run(
        [fp_probe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", out_mp3],
        capture_output=True, text=True, timeout=10,
    )
    return float(pr.stdout.strip() or 0.0)


def _synthesize_line_audios(sb: dict, tmp_dir: str, voice: Optional[str] = None) -> Tuple[List[Optional[str]], List[float]]:
    """Concurrently synthesize per-line MiniMax-Speech segments for strict A/V sync."""
    from concurrent.futures import ThreadPoolExecutor
    lines = sb.get("lines") or []
    paths: List[Optional[str]] = [None] * len(lines)
    durs: List[float] = [0.0] * len(lines)

    def _job(idx: int, speech: str):
        mp3 = os.path.join(tmp_dir, f"seg_{idx:02d}.mp3")
        try:
            dur = _tts_one_segment(speech, mp3, voice=voice)
            if dur > 0.05:
                return idx, mp3, dur
        except Exception:
            pass
        return idx, None, 0.0

    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = []
        for idx, item in enumerate(lines):
            sp = str(item.get("speech") or "").strip()
            if sp:
                futs.append(ex.submit(_job, idx, sp))
        for fut in futs:
            idx, mp3, dur = fut.result()
            paths[idx] = mp3
            durs[idx] = dur
    return paths, durs


def _mux_synced_audios(mp4_path: str, audio_events: List[Tuple[str, float]]) -> None:
    """Place each per-line MP3 at its exact millisecond offset and mux into MP4."""
    import shutil, subprocess, tempfile
    if not audio_events:
        return
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    with tempfile.TemporaryDirectory(prefix="hwmux_") as td:
        out_mux = os.path.join(td, "muxed.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-i", mp4_path]
        filter_parts = []
        mix_labels = []
        for k, (mp3_path, start_sec) in enumerate(audio_events):
            cmd.extend(["-i", mp3_path])
            delay_ms = max(0, int(round(start_sec * 1000)))
            lbl = f"a{k}"
            filter_parts.append(
                f"[{k+1}:a]aformat=sample_rates=44100:channel_layouts=stereo,adelay={delay_ms}|{delay_ms}[{lbl}]"
            )
            mix_labels.append(f"[{lbl}]")
        n = len(audio_events)
        if n == 1:
            filter_parts.append(f"{mix_labels[0]}anull[aout]")
        else:
            filter_parts.append(
                f"{''.join(mix_labels)}amix=inputs={n}:duration=longest:dropout_transition=0:normalize=0,alimiter=limit=0.95[aout]"
            )
        cmd.extend([
            "-filter_complex", ";".join(filter_parts),
            "-map", "0:v:0", "-map", "[aout]",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "128k",
            "-shortest", "-movflags", "+faststart", out_mux,
        ])
        subprocess.run(cmd, check=True, timeout=90)
        shutil.move(out_mux, mp4_path)


def _build_narration_text(sb: dict, target_sec: float) -> str:
    """Use Kimi (fast low-effort) to turn the storyboard into natural spoken Chinese teacher narration."""
    lines_txt = "\n".join(str(x.get("content", "")) for x in (sb.get("lines") or []) if x.get("kind") != "sketch")
    target_chars = max(60, min(320, int(target_sec * 3.6)))
    prompt = (
        f"请把下面这道数学题的手写解答过程，改写成一段自然流畅、像大学数学老师在黑板前边写边讲的【中文口播解说词】。"
        f"要求：1) 字数严格控制在约 {target_chars} 字左右；2) 把所有 LaTeX 符号都转成自然中文口语（如 x 平方、二分之三 x、n 趋于无穷、根号下 C 减 x 平方），绝对不要出现任何反斜杠、美元符号或英文代码；"
        f"3) 直接输出纯中文解说词，不要标题或多余说明。\n\n"
        f"题目：{sb.get('problem','')}\n解答步骤：\n{lines_txt}"
    )
    for model in KIMI_MODELS:
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.3,
            "max_tokens": 900,
            "reasoning_effort": "low",
            "stream": False,
        }).encode("utf-8")
        req = urllib.request.Request(
            KIMI_URL, data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {KIMI_KEY}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=45) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            txt = (d["choices"][0]["message"]["content"] or "").strip()
            txt = re.sub(r"[\\$`*#]", "", txt).strip()
            if len(txt) >= 15:
                return txt
        except Exception:
            continue
    return ""


def _dub_mp4_with_minimax(mp4_path: str, sb: dict, video_dur: float, progress_cb=None) -> None:
    """Synthesize Chinese teacher voice via local Magpie MiniMax-Speech and mux into MP4."""
    import shutil, subprocess, tempfile
    if progress_cb:
        progress_cb("dub", 88)
    narration = _build_narration_text(sb, video_dur)
    if not narration:
        return
    if progress_cb:
        progress_cb("dub", 92)
    payload = json.dumps({
        "model": MINIMAX_SPEECH_MODEL,
        "input": narration,
        "voice": MINIMAX_SPEECH_VOICE,
        "speed": 1.05,
    }).encode("utf-8")
    req = urllib.request.Request(
        MINIMAX_SPEECH_URL, data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KIMI_KEY}"},
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        audio_bytes = resp.read()
    if len(audio_bytes) < 1024:
        return

    if progress_cb:
        progress_cb("dub", 96)
    ff = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    fp_probe = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"
    with tempfile.TemporaryDirectory(prefix="hwdub_") as td:
        raw_mp3 = os.path.join(td, "dub.mp3")
        out_mux = os.path.join(td, "muxed.mp4")
        with open(raw_mp3, "wb") as f:
            f.write(audio_bytes)
        # Probe audio duration to gently fit video duration if slightly longer
        afilter = "aformat=sample_rates=44100:channel_layouts=stereo"
        try:
            pr = subprocess.run(
                [fp_probe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", raw_mp3],
                capture_output=True, text=True, timeout=10,
            )
            aud_dur = float(pr.stdout.strip() or 0)
            if aud_dur > video_dur - 0.5 and video_dur > 5.0:
                ratio = min(1.30, max(1.0, aud_dur / max(video_dur - 0.6, 1.0)))
                afilter = f"atempo={ratio:.3f}," + afilter
        except Exception:
            pass
        subprocess.run(
            [ff, "-y", "-hide_banner", "-loglevel", "error",
             "-i", mp4_path, "-i", raw_mp3,
             "-map", "0:v:0", "-map", "1:a:0",
             "-c:v", "copy", "-af", afilter, "-c:a", "aac", "-b:a", "128k",
             "-shortest", "-movflags", "+faststart", out_mux],
            check=True, timeout=60,
        )
        shutil.move(out_mux, mp4_path)


def generate_handwrite_video(
    exercise_label: str,
    stem: str,
    reference_sol: str,
    out_mp4: str,
    dub: bool = False,
    voice: Optional[str] = None,
    progress_cb: Optional[Callable[[str, int], None]] = None,
) -> str:
    """Full pipeline: Kimi storyboard -> per-line synced TTS (if dub) -> stroke-by-stroke 1080p MP4."""
    import tempfile
    if progress_cb:
        progress_cb("llm", 15)
    sb = call_kimi_storyboard(exercise_label, stem, reference_sol)

    with tempfile.TemporaryDirectory(prefix="hwsync_") as td:
        seg_paths: List[Optional[str]] = []
        seg_durs: List[float] = []
        has_synced_audio = False

        if dub:
            if progress_cb:
                progress_cb("dub", 25)
            seg_paths, seg_durs = _synthesize_line_audios(sb, td, voice=voice)
            has_synced_audio = any(p is not None and d > 0.05 for p, d in zip(seg_paths, seg_durs))

        if progress_cb:
            progress_cb("render", 35)
        strokes, header, problem, timeline = build_strokes_from_storyboard(
            sb,
            line_audio_durs=seg_durs if has_synced_audio else None,
            return_timeline=True,
        )
        if not strokes:
            raise RuntimeError("No strokes generated from storyboard")

        render_cap = 55 if dub else 63
        def _on_render_pct(pct: int):
            if progress_cb:
                progress_cb("render", 35 + int(pct * (render_cap / 100.0)))

        # Ensure tail_hold covers any remaining audio after the last stroke finishes
        last_stroke_t = max((st.t1 for st in strokes), default=10.0)
        last_aud_t = max((ev["aud_end"] for ev in timeline), default=0.0)
        tail_hold = max(2.4, (last_aud_t - last_stroke_t) + 1.2)

        render_handwriting_video(
            strokes=strokes,
            out_mp4=out_mp4,
            header_title=header,
            problem_text=problem,
            fps=24,
            tail_hold=tail_hold,
            silent=True,
            progress_cb=_on_render_pct,
        )

        if dub:
            try:
                if has_synced_audio:
                    if progress_cb:
                        progress_cb("dub", 94)
                    audio_events = [
                        (seg_paths[ev["idx"]], ev["start"])
                        for ev in timeline
                        if ev["idx"] < len(seg_paths) and seg_paths[ev["idx"]]
                    ]
                    _mux_synced_audios(out_mp4, audio_events)
                else:
                    vid_dur = last_stroke_t + tail_hold
                    _dub_mp4_with_minimax(out_mp4, sb, vid_dur, progress_cb=progress_cb)
            except Exception:
                pass
    if progress_cb:
        progress_cb("done", 100)
    return out_mp4
