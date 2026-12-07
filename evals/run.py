#!/usr/bin/env python3
"""同じ質問を3通りの条件でモデルに投げ、答えと使用量を記録する。

  python3 evals/run.py              長さの計測（evals/prompts/ja.txt）
  python3 evals/run.py fidelity     中身の検査（evals/prompts/fidelity.json）

ログイン済みの `claude` コマンドが必要。モデルを呼ぶので料金や利用枠を使う。

環境変数:
  MIJIKAKU_EVAL_MODEL    使うモデル名（省略時は claude コマンドの既定）
  MIJIKAKU_EVAL_CMD      claude コマンドの場所（既定: claude）
  MIJIKAKU_EVAL_TIMEOUT  1回の待ち時間の上限・秒（既定: 300）

途中で失敗したら、できた分を *.partial.json に書いて終了コード 1 で止まる。
完成した記録（results.json / fidelity.json）には手を付けない。
"""
from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

RETRY_WAITS = (5, 20)


class CallError(RuntimeError):
    pass


def call_model(cmd: str, model: str | None, system_file: Path, prompt: str, workdir: str, timeout: int) -> dict:
    """claude コマンドを1回呼び、答えと使用量を返す。"""
    args = [
        cmd,
        "-p",
        prompt,
        "--output-format",
        "json",
        "--system-prompt-file",
        str(system_file),
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-session-persistence",
    ]
    if model:
        args += ["--model", model]
    try:
        done = subprocess.run(args, cwd=workdir, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        raise CallError(f"{timeout} 秒で応答なし") from exc
    except FileNotFoundError as exc:
        raise CallError(f"コマンドが見つかりません: {cmd}") from exc
    try:
        payload = json.loads(done.stdout)
    except json.JSONDecodeError as exc:
        tail = (done.stderr or done.stdout).strip()[-300:]
        raise CallError(f"応答を読めません（終了コード {done.returncode}）: {tail}") from exc
    if payload.get("is_error") or done.returncode != 0:
        raise CallError(str(payload.get("result") or f"終了コード {done.returncode}")[:300])
    answer = payload.get("result")
    if not isinstance(answer, str) or not answer.strip():
        raise CallError("答えが空です")
    usage = payload.get("usage") or {}
    return {
        "answer": answer,
        "usage": {
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "cache_creation_input_tokens": usage.get("cache_creation_input_tokens", 0),
            "cache_read_input_tokens": usage.get("cache_read_input_tokens", 0),
            "total_cost_usd": payload.get("total_cost_usd", 0),
        },
    }


def call_with_retry(*args, **kwargs) -> dict:
    last: CallError | None = None
    for attempt in range(len(RETRY_WAITS) + 1):
        try:
            return call_model(*args, **kwargs)
        except CallError as exc:
            last = exc
            if attempt < len(RETRY_WAITS):
                wait = RETRY_WAITS[attempt] * float(os.environ.get("MIJIKAKU_EVAL_RETRY_SCALE", "1"))
                time.sleep(wait)
    assert last is not None
    raise last


def cli_version(cmd: str) -> str:
    try:
        done = subprocess.run([cmd, "--version"], capture_output=True, text=True, timeout=30)
        return done.stdout.strip() or "不明"
    except (OSError, subprocess.TimeoutExpired):
        return "不明"


def main(argv: list[str]) -> int:
    kind = argv[1] if len(argv) > 1 else "length"
    if kind == "length":
        prompts = common.load_length_prompts()
        out_name = "results"
    elif kind == "fidelity":
        prompts = [case["prompt"] for case in common.load_fidelity_cases()]
        out_name = "fidelity"
    else:
        print(__doc__, file=sys.stderr)
        return 2

    cmd = os.environ.get("MIJIKAKU_EVAL_CMD", "claude")
    model = os.environ.get("MIJIKAKU_EVAL_MODEL") or None
    timeout = int(os.environ.get("MIJIKAKU_EVAL_TIMEOUT", "300"))
    out_dir = Path(os.environ.get("MIJIKAKU_EVAL_OUT", str(common.EVALS / "snapshots")))
    out_dir.mkdir(parents=True, exist_ok=True)

    arms: dict[str, list] = {arm: [None] * len(prompts) for arm in common.ARMS}
    usage: dict[str, list] = {arm: [None] * len(prompts) for arm in common.ARMS}
    meta = {
        "kind": kind,
        "model": model or "claude コマンドの既定",
        "cli_version": cli_version(cmd),
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "n_prompts": len(prompts),
        "base_prompt": common.BASE_PROMPT,
        "control_prompt": common.CONTROL_PROMPT,
        "runs_per_cell": 1,
    }
    error: str | None = None

    with tempfile.TemporaryDirectory() as workdir, tempfile.TemporaryDirectory() as promptdir:
        system_files = {}
        for arm in common.ARMS:
            path = Path(promptdir) / f"{arm}.txt"
            path.write_text(common.system_prompt(arm), encoding="utf-8")
            system_files[arm] = path
        total = len(prompts) * len(common.ARMS)
        count = 0
        for i, prompt in enumerate(prompts):
            for arm in common.ARMS:
                count += 1
                print(f"[{count}/{total}] {arm} / 質問 {i + 1}", file=sys.stderr)
                try:
                    result = call_with_retry(cmd, model, system_files[arm], prompt, workdir, timeout)
                except CallError as exc:
                    error = f"{arm} / 質問 {i + 1}: {exc}"
                    break
                arms[arm][i] = result["answer"]
                usage[arm][i] = result["usage"]
            if error:
                break

    data = {"metadata": meta, "prompts": prompts, "arms": arms, "usage": usage}
    if error:
        meta["partial"] = True
        meta["error"] = error
        partial = out_dir / f"{out_name}.partial.json"
        partial.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"失敗: {error}", file=sys.stderr)
        print(f"できた分は {partial} に書きました。完成した記録は変えていません。", file=sys.stderr)
        return 1

    final = out_dir / f"{out_name}.json"
    final.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"記録: {final}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
