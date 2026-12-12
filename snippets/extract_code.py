"""Manim / Python 代码提取器（兼容 muse2api 网页 DOM 抓取残留的首行语言标签）。"""

import re

CODE_BLOCK_RE = re.compile(r"```(?:python3?|py)?\s*\n(.*?)```", re.S | re.I)


def extract_code(text: str) -> str:
    """从模型回复里取出 Python 代码，并剥离 muse2api 残留的首行裸 `python`/`py` 标签。"""
    if not text:
        return ""
    m = CODE_BLOCK_RE.search(text)
    code = m.group(1) if m else text
    code = code.strip().strip("`").strip("\n")
    # 关键修复：muse.ai 网页代码块顶部语言标签经 DOM 抓取后会变成裸首行 "python"
    code = re.sub(r"^(?:python3?|py)\s*\n+", "", code, flags=re.I)
    return code
