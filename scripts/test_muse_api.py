#!/usr/bin/env python3
"""一键验证 muse2api 账号池状态与 muse-spark 对话连通性。"""

import json
import os
import sys
import urllib.request

BASE_URL = os.environ.get("MUSE2API_BASE_URL", "http://127.0.0.1:18610").rstrip("/")
API_KEY = os.environ.get("MUSE2API_KEY", "")

if not API_KEY:
    print("请先设置环境变量 MUSE2API_KEY，例如: export MUSE2API_KEY=m2a_xxx")
    sys.exit(1)

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}


def req(path: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    r = urllib.request.Request(f"{BASE_URL}{path}", data=data, headers=HEADERS)
    with urllib.request.urlopen(r, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    print(f"[1/2] 检查账号池: {BASE_URL}/admin/accounts")
    acc = req("/admin/accounts")
    accounts = acc.get("accounts", [])
    print(f"      当前账号数: {len(accounts)}")
    for a in accounts:
        print(f"      - {a.get('label')} (enabled={a.get('enabled')})")
    if not accounts:
        print("      [!] 账号池为空，请先导入 muse.ai Cookie")
        sys.exit(1)

    print("[2/2] 测试 muse-spark 对话...")
    res = req(
        "/v1/chat/completions",
        {
            "model": "muse-spark",
            "messages": [{"role": "user", "content": "用一句话自我介绍，不超过20个字"}],
        },
    )
    msg = res["choices"][0]["message"]["content"]
    print(f"      回复成功: {msg}")


if __name__ == "__main__":
    main()
