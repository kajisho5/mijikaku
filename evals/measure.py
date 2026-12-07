#!/usr/bin/env python3
"""記録（evals/snapshots/results.json）から、読むのにかかる時間を比べる。

モデルは呼ばない。通信もしない。

  python3 evals/measure.py [記録ファイル]

スキル自身の効果は「mijikaku」対「一言だけ」で見る。「なし」との比較は、
一言の効果とスキルの効果が混ざるので参考にとどめる。

読む秒数は、1分に READ_CHARS_PER_MIN 字読むと仮定した見積もり。
"""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


# 黙読の速さの仮定（字/分）。人や文章で変わるので、秒数は見積もりとして扱う。
READ_CHARS_PER_MIN = 500


def reading_seconds(text: str) -> float:
    """読むのにかかる秒数の見積もり。"""
    return text_length(text) * 60 / READ_CHARS_PER_MIN


def sentence_stats(text: str) -> dict:
    """一文目の長さ、いちばん長い文の長さ、文の数。"""
    sentences = common.split_sentences(text)
    if not sentences:
        return {"first": 0, "longest": 0, "count": 0}
    return {"first": len(sentences[0]), "longest": max(len(s) for s in sentences), "count": len(sentences)}


def text_length(text: str) -> int:
    """空白と改行を除いた文字数。"""
    return len("".join(text.split()))


def summarize(values: list[float]) -> dict:
    return {
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "min": min(values),
        "max": max(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
    }


def reductions(base: list[float], target: list[float]) -> list[float]:
    """質問ごとの減り方（%）。プラスが短くなった側。"""
    return [(b - t) * 100 / b for b, t in zip(base, target) if b > 0]


def build_report(data: dict) -> str:
    lengths = {arm: [text_length(t) for t in data["arms"][arm]] for arm in common.ARMS}
    meta = data["metadata"]
    lines = [
        f"モデル: {meta.get('model')} / {meta.get('cli_version')} / {meta.get('generated_at')}",
        f"質問数: {meta.get('n_prompts')}、1問につき {meta.get('runs_per_cell', 1)} 回",
        "",
        f"## 答えの文字数（空白を除く）　札: {common.evidence_label(data)}",
        "",
        "| 条件 | 中央値 | 平均 | 最小 | 最大 | ばらつき |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for arm in common.ARMS:
        s = summarize(lengths[arm])
        lines.append(
            f"| {common.ARM_LABELS[arm]} | {s['median']:.0f} | {s['mean']:.0f} | {s['min']:.0f} | {s['max']:.0f} | {s['stdev']:.0f} |"
        )
    lines += [
        "",
        f"## 読む時間と文の形　札: 見積もり（1分 {READ_CHARS_PER_MIN} 字と仮定）",
        "",
        "| 条件 | 読む秒数 | 一文目の字数 | いちばん長い文の字数 | 文の数 |",
        "|---|---:|---:|---:|---:|",
    ]
    for arm in common.ARMS:
        stats = [sentence_stats(t) for t in data["arms"][arm]]
        seconds = statistics.median(reading_seconds(t) for t in data["arms"][arm])
        lines.append(
            f"| {common.ARM_LABELS[arm]} | {seconds:.0f} | "
            f"{statistics.median(s['first'] for s in stats):.0f} | "
            f"{statistics.median(s['longest'] for s in stats):.0f} | "
            f"{statistics.median(s['count'] for s in stats):.0f} |"
        )
    lines += ["", "値はどれも中央値。", "", "## 減り方（質問ごとに比べた値）", "", "| 比べ方 | 中央値 | 平均 | 最小 | 最大 |", "|---|---:|---:|---:|---:|"]
    for label, base in (("mijikaku 対 一言だけ（スキル自身の効果）", "hitokoto"), ("mijikaku 対 なし（参考）", "nashi")):
        r = reductions(lengths[base], lengths["mijikaku"])
        s = summarize(r)
        lines.append(f"| {label} | {s['median']:.1f}% | {s['mean']:.1f}% | {s['min']:.1f}% | {s['max']:.1f}% |")

    usage = data.get("usage")
    if usage:
        lines += [
            "",
            "## トークン数　札: 提供元の実測",
            "",
            "出力には、利用者が読まない「考え中」の分が含まれることがある。",
            "",
            "| 条件 | 出力の中央値 | 入力の中央値（キャッシュ分を含む） |",
            "|---|---:|---:|",
        ]
        inputs = {}
        for arm in common.ARMS:
            rows = usage[arm]
            out = statistics.median(r["output_tokens"] for r in rows)
            inp = statistics.median(
                r["input_tokens"] + r.get("cache_creation_input_tokens", 0) + r.get("cache_read_input_tokens", 0)
                for r in rows
            )
            inputs[arm] = inp
            lines.append(f"| {common.ARM_LABELS[arm]} | {out:.0f} | {inp:.0f} |")
        added = inputs["mijikaku"] - inputs["hitokoto"]
        lines += ["", f"スキルが1回の呼び出しに足す入力: 約 {added:.0f} トークン（中央値の差）"]
    lines += [
        "",
        "注意: 1問につき1回だけの計測。長さと形しか見ていない。一文目で答えているか、中身が残ったかは score_fidelity.py で確かめる。",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else common.EVALS / "snapshots" / "results.json"
    if not path.is_file():
        print(f"記録がありません: {path}\n先に python3 evals/run.py を実行してください。", file=sys.stderr)
        return 2
    data = json.loads(path.read_text(encoding="utf-8"))
    try:
        common.validate_snapshot(data, common.load_length_prompts())
    except common.SnapshotError as exc:
        print(f"記録が不完全です: {exc}", file=sys.stderr)
        return 1
    print(build_report(data))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
