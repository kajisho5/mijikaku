#!/usr/bin/env python3
"""毎回読み込まれる「荷物」の大きさを一覧にする。

対象は Claude Code の置き場所（~/.claude と、プロジェクトの .claude）。
ほかのエージェントでは置き場所が違うので、--extra-dir でスキルのフォルダを足す。

使い方:
  python3 nimotsu_scan.py [プロジェクトのフォルダ] [--extra-dir <フォルダ> ...]

  --extra-dir  スキル（<名前>/SKILL.md）か指示ファイルが入ったフォルダを足す。何度でも指定できる。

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

import argparse
import os
import re
import sys
from pathlib import Path

INSTRUCTION_NAMES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")
FIELD = re.compile(r"^(name|description):\s*(.*)$")


REASON_UNREADABLE = "読めません（UTF-8 ではない）"
REASON_NO_FRONTMATTER = "数えられません（先頭に --- の設定欄がない）"
REASON_NO_FIELDS = "数えられません（name も description もない）"


def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8-sig")  # 先頭の BOM は読み飛ばす
    except (OSError, UnicodeDecodeError):
        return None


def skill_listing(text: str) -> tuple[str, str] | str:
    """SKILL.md の先頭の設定欄から、(名前, 説明文) を取り出す。取り出せないときは理由を返す。"""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return REASON_NO_FRONTMATTER
    fields: dict[str, str] = {}
    current: str | None = None
    block = False
    for line in lines[1:]:
        if line.strip() == "---":
            break
        match = FIELD.match(line)
        if match:
            current = match.group(1)
            value = match.group(2).strip()
            block = value in {">", "|", ">-", "|-", ">+", "|+"}
            fields[current] = "" if block else value.strip("\"'")
        elif current and line.startswith((" ", "\t")):
            fields[current] = (fields[current] + " " + line.strip()).strip()
        elif current and block and not line.strip():
            continue  # ブロック記法の中の空行は段落の区切り。読み続ける
        else:
            current = None
            block = False
    if "name" not in fields and "description" not in fields:
        return REASON_NO_FIELDS
    return fields.get("name", ""), fields.get("description", "")


def scan(user_dir: Path, project_dir: Path, extra_dirs: list[Path] | None = None) -> list[dict]:
    """荷物の一覧を返す。大きい順。数えられなかったものは reason を持つ。"""
    items: list[dict] = []
    seen: set[Path] = set()

    def add_instruction(path: Path, where: str) -> None:
        resolved = path.resolve()
        if resolved in seen or not path.is_file():
            return
        seen.add(resolved)
        text = read_text(path)
        items.append({"kind": "指示ファイル", "where": where, "name": str(path),
                      "chars": None if text is None else len(text),
                      "reason": REASON_UNREADABLE if text is None else None})

    def add_skill_file(skill_file: Path, where: str) -> None:
        resolved = skill_file.resolve()
        if resolved in seen:
            return
        seen.add(resolved)
        text = read_text(skill_file)
        listing = REASON_UNREADABLE if text is None else skill_listing(text)
        if isinstance(listing, str):
            items.append({"kind": "スキルの説明文", "where": where, "name": skill_file.parent.name, "chars": None, "reason": listing})
            return
        name, description = listing
        items.append({"kind": "スキルの説明文", "where": where, "name": name or skill_file.parent.name,
                      "chars": len(name) + len(description), "reason": None})

    def add_skills(folder: Path, where: str) -> None:
        if not folder.is_dir():
            return
        if (folder / "SKILL.md").is_file():
            add_skill_file(folder / "SKILL.md", where)  # スキルのフォルダそのものを渡された
        for skill_file in sorted(folder.glob("*/SKILL.md")):
            add_skill_file(skill_file, where)

    for name in INSTRUCTION_NAMES:
        add_instruction(user_dir / name, "利用者用")
        add_instruction(project_dir / name, "プロジェクト用")
        add_instruction(project_dir / ".claude" / name, "プロジェクト用")
    add_skills(user_dir / "skills", "利用者用")
    add_skills(project_dir / ".claude" / "skills", "プロジェクト用")
    for extra in extra_dirs or []:
        for name in INSTRUCTION_NAMES:
            add_instruction(extra / name, "追加")
        add_skills(extra, "追加")

    items.sort(key=lambda item: (item["chars"] is None, -(item["chars"] or 0), item["name"]))
    return items


def build_report(items: list[dict]) -> str:
    if not items:
        return "調べた場所に、指示ファイルもスキルも見つかりませんでした。"
    lines = ["| 荷物 | 種類 | 場所 | 文字数 |", "|---|---|---|---:|"]
    for item in items:
        size = item["reason"] if item["chars"] is None else f"{item['chars']:,}"
        lines.append(f"| {item['name']} | {item['kind']} | {item['where']} | {size} |")
    measured = [item["chars"] for item in items if item["chars"] is not None]
    skipped: dict[str, int] = {}
    for item in items:
        if item["chars"] is None:
            skipped[item["reason"]] = skipped.get(item["reason"], 0) + 1
    lines += ["", f"合計: {sum(measured):,} 文字（{len(measured)} 件）"]
    if skipped:
        detail = "、".join(f"{reason} {count}件" for reason, count in skipped.items())
        lines.append(f"数えられなかったもの: {sum(skipped.values())} 件（{detail}）。合計に入っていません。")
    lines += [
        "文字数はトークン数ではありません。大小の比べ合いに使ってください。",
        "つないだ道具（MCP）と、プラグインが持ち込むスキルは含みません。",
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("project", nargs="?")
    parser.add_argument("--extra-dir", action="append", default=[])
    parser.add_argument("-h", "--help", action="store_true")
    try:
        args = parser.parse_args(argv[1:])
    except SystemExit:
        print(__doc__, file=sys.stderr)
        return 2
    if args.help:
        print(__doc__, file=sys.stderr)
        return 2
    project_dir = Path(args.project) if args.project else Path.cwd()
    if not project_dir.is_dir():
        print(f"フォルダが見つかりません: {project_dir}", file=sys.stderr)
        return 2
    extras = []
    for folder in (Path(d) for d in args.extra_dir):
        if folder.is_dir():
            extras.append(folder)
        else:
            print(f"注意: 追加のフォルダが見つからないので飛ばします: {folder}")
    user_dir = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    items = scan(user_dir, project_dir, extras)
    print(build_report(items))
    if not user_dir.is_dir() and not args.extra_dir:
        print(f"注意: Claude Code の置き場所（{user_dir}）がありません。ほかのエージェントなら --extra-dir でスキルのフォルダを足してください。")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
