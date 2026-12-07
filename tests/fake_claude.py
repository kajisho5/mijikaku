#!/usr/bin/env python3
"""テスト専用の代役。本物の claude コマンドの代わりに、決まった形の応答を返す。

run.py の「呼び出し・記録・失敗時の扱い」を確かめるためだけに使う。
計測の数字を作る目的では使わない。
"""
import json
import os
import sys

if "--version" in sys.argv:
    print("0.0.0 (test double)")
    sys.exit(0)

mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
args = sys.argv[1:]
prompt = args[args.index("-p") + 1]
system_file = args[args.index("--system-prompt-file") + 1]
with open(system_file, encoding="utf-8") as f:
    system = f.read()

if mode == "error":
    print(json.dumps({"is_error": True, "result": "Authentication error"}))
    sys.exit(1)
if mode == "garbage":
    print("not json")
    sys.exit(0)

print(json.dumps({
    "is_error": False,
    "result": f"答え（指示 {len(system)} 文字）: {prompt[:10]}",
    "total_cost_usd": 0.001,
    "usage": {
        "input_tokens": len(system),
        "output_tokens": 12,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    },
}, ensure_ascii=False))
