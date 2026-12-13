#!/usr/bin/env python3
"""One-click patch for muse2api: enable native multimodal image_url vision in /v1/chat/completions."""
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/opt/muse2api")

# 1. Patch engine.py: attach reference_images in chat_stream()
ep = ROOT / "engine.py"
es = ep.read_text(encoding="utf-8")
old_cs = """    def chat_stream(self, cookies: dict, prompt: str, expires: dict | None = None,
                    timeout: int | None = None, account_id: str | None = None,
                    stop_event=None):
        """发一条消息，流式 yield 增量文本。"""
        timeout = int(timeout or getattr(self.cfg, "chat_timeout", 300))
        self.ensure_page(cookies, expires, account_id=account_id)
        self.reset_thread(for_chat=True)
        base_agent, base_text, _ = self._poll_chat()
        self._send(prompt)"""

new_cs = """    def chat_stream(self, cookies: dict, prompt: str, expires: dict | None = None,
                    timeout: int | None = None, account_id: str | None = None,
                    stop_event=None, reference_images: list[str] | None = None):
        """发一条消息，流式 yield 增量文本（支持多模态图片附件）。"""
        timeout = int(timeout or getattr(self.cfg, "chat_timeout", 300))
        self.ensure_page(cookies, expires, account_id=account_id)
        self.reset_thread(for_chat=True)
        if reference_images:
            self._attach_images(list(reference_images))
        base_agent, base_text, _ = self._poll_chat()
        self._send(prompt)"""

if "reference_images: list[str] | None = None" not in es:
    assert old_cs in es, "chat_stream signature not found in engine.py"
    ep.write_text(es.replace(old_cs, new_cs, 1), encoding="utf-8")
    print("PATCHED engine.py")
else:
    print("engine.py already patched")

# 2. Patch app.py: extract image_url from messages and pass through safe_chat_stream()
ap = ROOT / "app.py"
asrc = ap.read_text(encoding="utf-8")
if "def _extract_chat_images(" not in asrc:
    old_scs = """def safe_chat_stream(cookies: dict, prompt: str, expires: dict | None,
                     timeout: int, account_id: str | None):"""
    new_scs = """def safe_chat_stream(cookies: dict, prompt: str, expires: dict | None,
                     timeout: int, account_id: str | None,
                     reference_images: list[str] | None = None):"""
    assert old_scs in asrc
    asrc = asrc.replace(old_scs, new_scs, 1)

    old_ec = """                    for chunk in engine.chat_stream(
                        cur_cookies, prompt, cur_exp, timeout,
                        account_id=cur_id, stop_event=stop_event
                    ):"""
    new_ec = """                    for chunk in engine.chat_stream(
                        cur_cookies, prompt, cur_exp, timeout,
                        account_id=cur_id, stop_event=stop_event,
                        reference_images=reference_images
                    ):"""
    assert old_ec in asrc
    asrc = asrc.replace(old_ec, new_ec, 1)

    helper = """def _extract_chat_images(messages: list[ChatMessage]) -> list[str]:
    imgs = []
    for m in messages:
        if isinstance(m.content, list):
            for item in m.content:
                if isinstance(item, dict) and item.get("type") == "image_url":
                    iu = item.get("image_url")
                    url = iu.get("url") if isinstance(iu, dict) else (iu if isinstance(iu, str) else "")
                    if url:
                        imgs.append(url)
    return imgs


"""
    asrc = asrc.replace("def build_chat_prompt(", helper + "def build_chat_prompt(", 1)

    old_p = '    prompt = build_chat_prompt(req.messages) or (req.prompt or "").strip()'
    new_p = """    prompt = build_chat_prompt(req.messages) or (req.prompt or "").strip()
    _raw_chat_imgs = _extract_chat_images(req.messages)
    chat_images = _prepare_reference_images(_raw_chat_imgs) if _raw_chat_imgs else None"""
    assert old_p in asrc
    asrc = asrc.replace(old_p, new_p, 1)

    asrc = asrc.replace(
        "safe_chat_stream(cookies, prompt, expires, timeout, account_id=acc_id)",
        "safe_chat_stream(cookies, prompt, expires, timeout, account_id=acc_id, reference_images=chat_images)",
    )
    ap.write_text(asrc, encoding="utf-8")
    print("PATCHED app.py")
else:
    print("app.py already patched")
