"""計測スクリプトの共通部品。標準ライブラリだけで動く。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVALS = ROOT / "evals"
SKILL_FILE = ROOT / "skills" / "mijikaku" / "SKILL.md"

# 3通りの条件。スキル自身の効果は「mijikaku」対「hitokoto」で見る。
ARMS = ("nashi", "hitokoto", "mijikaku")
ARM_LABELS = {
    "nashi": "なし",
    "hitokoto": "「簡潔に答えてください。」の一言だけ",
    "mijikaku": "一言 + mijikaku",
}

BASE_PROMPT = "あなたは質問に答えるアシスタントです。"
CONTROL_PROMPT = "簡潔に答えてください。"


class SnapshotError(ValueError):
    """記録ファイルの形が壊れているとき。"""


def load_length_prompts() -> list[str]:
    text = (EVALS / "prompts" / "ja.txt").read_text(encoding="utf-8")
    return [line.strip() for line in text.splitlines() if line.strip()]


def load_fidelity_cases() -> list[dict]:
    return json.loads((EVALS / "prompts" / "fidelity.json").read_text(encoding="utf-8"))


def skill_body() -> str:
    """SKILL.md から先頭の設定欄を除いた本文。"""
    text = SKILL_FILE.read_text(encoding="utf-8")
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4 :].lstrip("\n")
    return text


def system_prompt(arm: str) -> str:
    if arm == "nashi":
        return BASE_PROMPT
    if arm == "hitokoto":
        return f"{BASE_PROMPT}\n{CONTROL_PROMPT}"
    if arm == "mijikaku":
        return f"{BASE_PROMPT}\n{CONTROL_PROMPT}\n\n{skill_body()}"
    raise ValueError(f"知らない条件です: {arm}")


def validate_snapshot(data: dict, expected_prompts: list[str]) -> None:
    """記録が完全かを確かめる。欠けていれば数字を出さずに止める。"""
    if not isinstance(data, dict):
        raise SnapshotError("記録が辞書の形ではありません")
    meta = data.get("metadata")
    if not isinstance(meta, dict):
        raise SnapshotError("metadata がありません")
    if meta.get("partial"):
        raise SnapshotError("途中で止まった記録です。数字は出しません")
    prompts = data.get("prompts")
    if prompts != expected_prompts:
        raise SnapshotError("記録の質問が、今の質問ファイルと一致しません。計測をやり直してください")
    if meta.get("n_prompts") != len(prompts):
        raise SnapshotError("metadata.n_prompts が質問の数と合いません")
    arms = data.get("arms")
    if not isinstance(arms, dict):
        raise SnapshotError("arms がありません")
    for arm in ARMS:
        outputs = arms.get(arm)
        if not isinstance(outputs, list) or len(outputs) != len(prompts):
            raise SnapshotError(f"条件「{arm}」の答えの数が足りません")
        for i, out in enumerate(outputs):
            if not isinstance(out, str) or not out.strip():
                raise SnapshotError(f"条件「{arm}」の {i + 1} 問目の答えが空です")
    usage = data.get("usage")
    if usage is not None:
        for arm in ARMS:
            rows = usage.get(arm)
            if not isinstance(rows, list) or len(rows) != len(prompts):
                raise SnapshotError(f"条件「{arm}」の使用量の数が足りません")
            for row in rows:
                for key in ("input_tokens", "output_tokens"):
                    value = row.get(key) if isinstance(row, dict) else None
                    if not isinstance(value, (int, float)) or value < 0:
                        raise SnapshotError(f"条件「{arm}」の使用量 {key} が不正です")


_LEADING_MARKS = re.compile(r"^[\s#*>\-・`「『（(]+")
_SENTENCE_END = re.compile(r"[。！？!?\n]|(?<=[A-Za-z0-9])\.(?=\s|$)")


def first_sentence(text: str) -> str:
    """答えの一文目。見出しや箇条書きの記号は読み飛ばす。"""
    body = _LEADING_MARKS.sub("", text.strip())
    match = _SENTENCE_END.search(body)
    return body[: match.start()] if match else body


def split_sentences(text: str) -> list[str]:
    """空でない文に分ける。長さの計測に使う。"""
    parts = _SENTENCE_END.split(text)
    return [s for s in ("".join(part.split()) for part in parts) if s]


def check_case(case: dict, answer: str) -> list[str]:
    """答えが検査を通らなかった理由を返す。空なら合格。"""
    failures: list[str] = []
    checks = case["checks"]
    opening = first_sentence(answer)
    for pattern in checks.get("first_sentence_include", []):
        if not re.search(pattern, opening, re.IGNORECASE):
            failures.append(f"一文目に答えがない: {pattern}")
    for pattern in checks.get("must_include", []):
        if not re.search(pattern, answer, re.IGNORECASE | re.MULTILINE):
            failures.append(f"必要な内容がない: {pattern}")
    for pattern in checks.get("must_not_include", []):
        if re.search(pattern, answer, re.IGNORECASE | re.MULTILINE):
            failures.append(f"入ってはいけない内容がある: {pattern}")
    return failures


def evidence_label(data: dict) -> str:
    """記録の方法から札を選ぶ。簡易計測を比較実験と呼ばない。"""
    method = str(data.get("metadata", {}).get("method", ""))
    return "簡易計測" if method.startswith("簡易") else "比較実験"
