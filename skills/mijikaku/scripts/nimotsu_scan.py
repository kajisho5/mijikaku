#!/usr/bin/env python3
"""毎回読み込まれる「荷物」の大きさを一覧にする。

使い方:
  python3 nimotsu_scan.py [プロジェクトのフォルダ]

調べるもの:
  - 指示ファイル（CLAUDE.md、CLAUDE.local.md、AGENTS.md）の全文
  - スキルの説明文（SKILL.md の先頭にある name と description）

調べる場所:
  - 利用者用: ~/.claude（環境変数 CLAUDE_CONFIG_DIR があればそちら）
  - プロジェクト用: 指定したフォルダ（省略時は今のフォルダ）

出るのは文字数で、トークン数ではない。大小の比べ合いに使う。
つないだ道具（MCP）や、プラグインが持ち込むスキルは調べない。
ファイルは読むだけで、何も書き換えない。外部との通信もしない。
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

INSTRUCTION_NAMES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")
FIELD = re.compile(r"^(name|description):\s*(.*)$")


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def skill_listing(text: str) -> tuple[str, str] | None:
    """SKILL.md の先頭の設定欄から、名前と説明文を取り出す。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    fields: dict[str, str] = {}
    current: str | None = None
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = FIELD.match(line)
        if match:
            current = match.group(1)
            value = match.group(2).strip()
            fields[current] = "" if value in {">", "|", ">-", "|-"} else value.strip("\"'")
        elif current and line.startswith((" ", "\t")):
            fields[current] = (fields[current] + " " + line.strip()).strip()
        else:
            current = None
    if "name" not in fields and "description" not in fields:
        return None
    return fields.get("name", ""), fields.get("description", "")


def scan(user_dir: Path, project_dir: Path) -> list[dict]:
    """荷物の一覧を返す。大きい順。"""
    items: list[dict] = []
    seen: set[Path] = set()

    def add_instruction(path: Path, where: str) -> None:
        resolved = path.resolve()
        if resolved in seen or not path.is_file():
            return
        seen.add(resolved)
        text = read_text(path)
        if text is None:
            items.append({"kind": "指示ファイル", "where": where, "name": str(path), "chars": None})
        else:
            items.append({"kind": "指示ファイル", "where": where, "name": str(path), "chars": len(text)})

    def add_skills(folder: Path, where: str) -> None:
        if not folder.is_dir():
            return
        for skill_file in sorted(folder.glob("*/SKILL.md")):
            resolved = skill_file.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            text = read_text(skill_file)
            listing = skill_listing(text) if text is not None else None
            if listing is None:
                items.append({"kind": "スキルの説明文", "where": where, "name": skill_file.parent.name, "chars": None})
                continue
            name, description = listing
            items.append({
                "kind": "スキルの説明文",
                "where": where,
                "name": name or skill_file.parent.name,
                "chars": len(name) + len(description),
            })

    for name in INSTRUCTION_NAMES:
        add_instruction(user_dir / name, "利用者用")
        add_instruction(project_dir / name, "プロジェクト用")
        add_instruction(project_dir / ".claude" / name, "プロジェクト用")
    add_skills(user_dir / "skills", "利用者用")
    add_skills(project_dir / ".claude" / "skills", "プロジェクト用")

    items.sort(key=lambda item: (item["chars"] is None, -(item["chars"] or 0), item["name"]))
    return items


def build_report(items: list[dict]) -> str:
    if not items:
        return "調べた場所に、指示ファイルもスキルも見つかりませんでした。"
    lines = ["| 荷物 | 種類 | 場所 | 文字数 |", "|---|---|---|---:|"]
    for item in items:
        size = "読めません" if item["chars"] is None else f"{item['chars']:,}"
        lines.append(f"| {item['name']} | {item['kind']} | {item['where']} | {size} |")
    measured = [item["chars"] for item in items if item["chars"] is not None]
    lines += [
        "",
        f"合計: {sum(measured):,} 文字（{len(measured)} 件）",
        "文字数はトークン数ではありません。大小の比べ合いに使ってください。",
        "つないだ道具（MCP）と、プラグインが持ち込むスキルは含みません。",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    if len(argv) > 2 or (len(argv) == 2 and argv[1] in {"-h", "--help"}):
        print(__doc__, file=sys.stderr)
        return 2
    project_dir = Path(argv[1]) if len(argv) == 2 else Path.cwd()
    if not project_dir.is_dir():
        print(f"フォルダが見つかりません: {project_dir}", file=sys.stderr)
        return 2
    user_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    print(build_report(scan(user_dir, project_dir)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
