"""Example: Green's Theorem + Singularity Cut-Out 3-Color Sketch & Synced Female Voiceover."""
import math
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kimi_storyboard as ks
from renderer import render_handwriting_video

a, b = 2.35, 1.38
ellipse_pts = [
    [round(a * math.cos(2 * math.pi * k / 48), 3), round(b * math.sin(2 * math.pi * k / 48), 3)]
    for k in range(49)
]
r_eps = 0.62

STORYBOARD = {
    "header": "高等数学 · 格林公式与奇点挖洞法",
    "problem": "计算 $\\int_L \\frac{-y\\,dx + x\\,dy}{x^2+y^2}$，其中 $L$ 为正向椭圆 $\\frac{x^2}{4}+y^2=1$。",
    "lines": [
        {"kind": "text", "content": "解：", "speech": "同学们好，这是一道非常经典的第二类曲线积分题，直接套格林公式很容易踩坑。"},
        {"kind": "text", "content": "记 $P = \\frac{-y}{x^2+y^2},\\; Q = \\frac{x}{x^2+y^2}$，原点 $(0,0)$ 是奇点。", "speech": "我们先记 P 和 Q，注意分母在原点处为零，所以原点是被积函数的奇点，不能直接在椭圆内部用格林公式。"},
        {"kind": "text", "content": "挖洞法：在 $L$ 内作小圆 $C_\\varepsilon: x^2+y^2=\\varepsilon^2$，围成区域 $D$。", "speech": "这里我们用经典的挖洞法，在椭圆内部挖去一个以原点为圆心的小圆，中间夹出的环形区域记作 D。"},
        {
            "kind": "sketch",
            "xlim": [-3.0, 3.0], "ylim": [-1.85, 1.85], "equal_aspect": True, "axes": True,
            "elements": [
                {"type": "curve", "points": ellipse_pts, "color": "ink", "width": 3.4},
                {"type": "line", "x0": 0.35, "y0": b * math.sqrt(1 - (0.35/a)**2), "x1": -0.25, "y1": b * math.sqrt(1 - (0.25/a)**2), "color": "ink", "arrow": True, "width": 3.2},
                {"type": "label", "x": 1.85, "y": 1.15, "text": "L^+", "color": "ink"},
                {"type": "hole", "x": 0.0, "y": 0.0, "color": "red", "width": 3.2},
                {"type": "arc", "cx": 0.0, "cy": 0.0, "r": r_eps, "a0": 0, "a1": 360, "color": "teal", "width": 3.2},
                {"type": "line", "x0": -0.18, "y0": r_eps, "x1": 0.22, "y1": r_eps - 0.03, "color": "teal", "arrow": True, "width": 2.8},
                {"type": "line", "x0": 0.0, "y0": 0.0, "x1": r_eps * 0.707, "y1": -r_eps * 0.707, "color": "red", "dashed": True, "width": 2.2},
                {"type": "label", "x": 0.52, "y": -0.68, "text": "C_\\varepsilon^-", "color": "teal"},
                {"type": "label", "x": -1.55, "y": 0.55, "text": "D", "color": "red"},
            ],
            "speech": "我们画出示意图：蓝黑色是正向椭圆 L，原点标出红色奇点，再画一个墨绿色顺时针小圆把奇点挖掉，中间就是区域 D。",
        },
        {"kind": "text", "content": "在区域 $D$ 内 $P,Q$ 连续可偏导，且容易算得", "speech": "在挖掉奇点后的区域 D 内，P 和 Q 处处连续可偏导，求偏导相减正好等于零。"},
        {"kind": "display", "content": "\\frac{\\partial Q}{\\partial x} - \\frac{\\partial P}{\\partial y} = \\frac{y^2 - x^2}{(x^2+y^2)^2} - \\frac{y^2 - x^2}{(x^2+y^2)^2} = 0.", "speech": "偏 Q 偏 x 减去 偏 P 偏 y，两项完全抵消，恒等于零。"},
        {"kind": "text", "content": "由格林公式，沿外边界 $L^+$ 与内边界 $C_\\varepsilon^-$ 积分之和为零：", "speech": "根据复连通区域的格林公式，沿外椭圆正向的积分，就等于沿内小圆正向的积分。"},
        {"kind": "display", "content": "I = \\int_{C_\\varepsilon^+} \\frac{-y\\,dx + x\\,dy}{\\varepsilon^2}.", "speech": "这样就把复杂的椭圆积分，瞬间转化成了半径为 epsilon 的小圆积分。"},
        {"kind": "text", "content": "令 $x = \\varepsilon\\cos\\theta,\\; y = \\varepsilon\\sin\\theta\\; (0 \\leq \\theta \\leq 2\\pi)$，代入得", "speech": "最后用极坐标参数化，令 x 等于 epsilon cos theta，y 等于 epsilon sin theta，代入化简。"},
        {"kind": "final", "content": "I = \\int_0^{2\\pi} \\frac{\\varepsilon^2(\\sin^2\\theta + \\cos^2\\theta)}{\\varepsilon^2}\\,d\\theta = 2\\pi.", "speech": "分子分母的 epsilon 平方消去，被积函数就是一，从零积到二派，最终答案等于二派！"},
    ],
}

if __name__ == "__main__":
    out_mp4 = sys.argv[1] if len(sys.argv) > 1 else "promo_green_formula.mp4"
    voice = os.environ.get("VOICE", "female")
    with tempfile.TemporaryDirectory(prefix="hwpromo_") as td:
        seg_paths, seg_durs = ks._synthesize_line_audios(STORYBOARD, td, voice=voice)
        strokes, header, problem, timeline = ks.build_strokes_from_storyboard(
            STORYBOARD, seed=2026, line_audio_durs=seg_durs, return_timeline=True
        )
        last_stroke_t = max(st.t1 for st in strokes)
        last_aud_t = max(ev["aud_end"] for ev in timeline)
        tail_hold = max(2.6, (last_aud_t - last_stroke_t) + 1.4)
        render_handwriting_video(
            strokes=strokes, out_mp4=out_mp4, header_title=header,
            problem_text=problem, fps=24, tail_hold=tail_hold, silent=True,
        )
        audio_events = [
            (seg_paths[ev["idx"]], ev["start"])
            for ev in timeline
            if ev["idx"] < len(seg_paths) and seg_paths[ev["idx"]]
        ]
        ks._mux_synced_audios(out_mp4, audio_events)
    print(f"Generated: {out_mp4}")
