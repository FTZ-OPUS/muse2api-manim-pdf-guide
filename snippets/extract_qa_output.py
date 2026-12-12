"""LaTeX PDF 讲义提取器（兼容 muse2api 代码块包裹，避免 muse.ai KaTeX 破坏裸公式）。"""

import re

MUSE_LATEX_HINT = (
    "\n\n（重要：请务必把完整的 LaTeX 源码放在一个 ```latex ... ``` 代码块内输出，"
    "不要在代码块外直接写裸公式，以免网页渲染破坏源码。）"
)


def append_muse_latex_hint(messages: list[dict], route_key: str) -> list[dict]:
    """仅当走 muse 线路时追加代码块输出约束，不影响其他模型线路。"""
    if route_key != "muse" or not messages:
        return messages
    last = messages[-1]
    if isinstance(last.get("content"), str):
        messages = list(messages)
        messages[-1] = {**last, "content": last["content"] + MUSE_LATEX_HINT}
    return messages


def extract_qa_output(text: str) -> tuple[str, str]:
    """从模型回复中拆分 (md, tex)，兼容 ```latex 围栏与末尾重复 <<<TEX>>> 标记。"""
    md = ""
    m = re.search(r"<<<MD>>>\s*(.*?)\s*(?=<<<TEX>>>|$)", text or "", re.S)
    if m:
        md = m.group(1).strip()
    t = re.search(r"<<<TEX>>>\s*(.*?)\s*$", text or "", re.S)
    tex = t.group(1).strip() if (m or t) else ""

    if not tex:
        fenced = re.findall(r"```(?:latex|tex)?\s*(.*?)\s*```", text or "", flags=re.S | re.I)
        doc_blk = next((b.strip() for b in fenced if "\\documentclass" in b), "")
        tex = doc_blk or re.sub(r"^```(latex|tex)?\s*|\s*```$", "", (text or "").strip(), flags=re.S)
        if md:
            tex = tex.replace(md, "").strip()
    else:
        tex = re.sub(r"<<<TEX>>>\s*$", "", tex).strip()
        fenced = re.findall(r"```(?:latex|tex)?\s*(.*?)\s*```", tex, flags=re.S | re.I)
        doc_blk = next((b.strip() for b in fenced if "\\documentclass" in b), "")
        if doc_blk:
            tex = doc_blk
    return md, tex
