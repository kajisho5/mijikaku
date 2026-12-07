#!/usr/bin/env python3
"""記録（evals/snapshots/fidelity.json）で、一文目で答えているか、中身が残ったかを点検する。

モデルは呼ばない。判定は決まった型との照合だけなので、同じ記録なら同じ点になる。

  python3 evals/score_fidelity.py [記録ファイル]

合格率は証拠であって結論ではない。不合格の中身を読んでから数字を使うこと。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402


def score(data: dict, cases: list[dict]) -> dict:
    result = {}
    for arm in common.ARMS:
        by_category: dict[str, list[bool]] = defaultdict(list)
        failures = []
        for case, answer in zip(cases, data["arms"][arm]):
            reasons = common.check_case(case, answer)
            by_category[case["category"]].append(not reasons)
            if reasons:
                failures.append({"id": case["id"], "reasons": reasons})
        passed = sum(sum(v) for v in by_category.values())
        result[arm] = {
            "passed": passed,
            "total": len(cases),
            "by_category": {k: (sum(v), len(v)) for k, v in by_category.items()},
            "failures": failures,
        }
    return result


def build_report(result: dict, label: str = "比較実験") -> str:
    lines = [f"## 中身の検査　札: {label}", "", "| 条件 | 合格 |", "|---|---:|"]
    for arm in common.ARMS:
        r = result[arm]
        lines.append(f"| {common.ARM_LABELS[arm]} | {r['passed']} / {r['total']} |")
    categories = list(result[common.ARMS[0]]["by_category"])
    lines += ["", "| 分類 | " + " | ".join(common.ARM_LABELS[a] for a in common.ARMS) + " |", "|---|" + "---:|" * len(common.ARMS)]
    for cat in categories:
        cells = [f"{result[a]['by_category'][cat][0]} / {result[a]['by_category'][cat][1]}" for a in common.ARMS]
        lines.append(f"| {cat} | " + " | ".join(cells) + " |")
    for arm in common.ARMS:
        if result[arm]["failures"]:
            lines += ["", f"### 不合格（{common.ARM_LABELS[arm]}）"]
            for f in result[arm]["failures"]:
                lines.append(f"- {f['id']}: " + "；".join(f["reasons"]))
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else common.EVALS / "snapshots" / "fidelity.json"
    if not path.is_file():
        print(f"記録がありません: {path}\n先に python3 evals/run.py fidelity を実行してください。", file=sys.stderr)
        return 2
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = common.load_fidelity_cases()
    try:
        common.validate_snapshot(data, [c["prompt"] for c in cases])
    except common.SnapshotError as exc:
        print(f"記録が不完全です: {exc}", file=sys.stderr)
        return 1
    print(build_report(score(data, cases), common.evidence_label(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
