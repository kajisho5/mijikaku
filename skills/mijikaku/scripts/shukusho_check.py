#!/usr/bin/env python3
"""覚え書きを縮める前の控え作りと、縮めた後の点検。

使い方:
  python3 shukusho_check.py backup <ファイル>
  python3 shukusho_check.py check <控え> <縮めた後のファイル> [--ok-missing 1,2,3]

  --ok-missing  わざと消した数値をカンマ区切りで申告する（例の番号をまとめたときなど）。
                申告した数値は、消えても移っても不合格にしない。結果に必ず表示する。

控えは作業の始めに1つだけ作り、点検も戻すのもその控えで行う。
残すのは最初の控えと直近の2つ。古いものは backup のときに消して表示する。
控えは名前の形だけで見分けるので、控えのフォルダに手でファイルを置かないこと。

終了コード: 0 合格 / 1 不合格 / 2 対象外または秘密情報の疑い

点検は形（見出し・コード・URL・数値など）が保たれたことだけを確かめる。
意味が同じであることは証明しない。外部との通信はしない。
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
from datetime import datetime
import sys
from pathlib import Path

ALLOWED_SUFFIXES = {".md", ".txt", ""}

SECRET_NAME = re.compile(
    r"(^\.env($|\.)|credential|secret|\.netrc$|\.pem$|\.key$|\.p12$|\.pfx$|id_rsa|id_ed25519|\.npmrc$|\.pypirc$)",
    re.IGNORECASE,
)

SECRET_CONTENT = [
    ("秘密鍵の囲み", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("AWS のアクセスキー", re.compile(r"\b(AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("GitHub のトークン", re.compile(r"\b(ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{30,}\b")),
    ("モデル提供元の API キー", re.compile(r"\bsk-(ant-)?[A-Za-z0-9_-]{24,}\b")),
    ("Slack のトークン", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b")),
    ("Google の API キー", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
]

FENCE = re.compile(r"^(`{3,}|~{3,})")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
INLINE_CODE = re.compile(r"`([^`\n]+)`")
URL = re.compile(r"https?://[^\s<>()\"'`）」、。]+")
# 日付や時刻（2026-12-07、17:00）は1つの数値として扱う。入れ替えを見逃さないため
NUMBER = re.compile(r"\d+(?:[.,:/\-]\d+)*")
# 箇条書きの番号とみなすのは 1〜99 だけ。行頭の年号や金額（2026.、500.）は数値として点検する
LIST_NUMBER = re.compile(r"^\s*\d{1,2}[.)]\s")
TABLE_ROW = re.compile(r"^\s*\|.*\|\s*$")
NEGATION = re.compile(
    r"ない|ません|禁止|せず|だけ|のみ|以外|ただし|\b(?:not|never|no|only|except)\b",
    re.IGNORECASE,
)


def refuse_reason(path: Path, text: str | None) -> str | None:
    """対象外や秘密情報の疑いがあれば、その理由を返す。"""
    if SECRET_NAME.search(path.name):
        return f"名前が秘密情報らしいファイルです: {path.name}"
    if path.suffix.lower() not in ALLOWED_SUFFIXES:
        return f"対象外の種類です（{path.suffix}）。縮めてよいのは .md、.txt、拡張子なしだけです"
    if text is not None:
        for label, pattern in SECRET_CONTENT:
            if pattern.search(text):
                return f"中に{label}らしい文字列があります"
    return None


def split_parts(text: str) -> dict:
    """文章を、点検に使う部品に分ける。"""
    lines = text.splitlines()
    frontmatter = ""
    start = 0
    unclosed = False
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                frontmatter = "\n".join(lines[: i + 1])
                start = i + 1
                break
        else:
            unclosed = True

    headings: list[str] = []
    blocks: list[str] = []
    prose: list[str] = []
    table_rows = 0
    fence_mark: str | None = None
    current: list[str] = []
    for line in lines[start:]:
        stripped_line = line.strip()
        match = FENCE.match(stripped_line)
        if match and fence_mark is None and len(stripped_line) > len(match.group(1)) * 2 and stripped_line.endswith(match.group(1)):
            match = None  # ```code``` のように1行で閉じている行は囲みの始まりにしない
        if fence_mark is None:
            if match:
                fence_mark = match.group(1)
                current = [line]
                continue
            heading = HEADING.match(line)
            if heading:
                headings.append(f"{heading.group(1)} {heading.group(2)}")
            if TABLE_ROW.match(line):
                table_rows += 1
            prose.append(line)
        else:
            current.append(line)
            stripped = line.strip()
            if stripped.startswith(fence_mark[0] * len(fence_mark)) and set(stripped) == {fence_mark[0]}:
                blocks.append("\n".join(current))
                fence_mark = None
    if fence_mark is not None:
        blocks.append("\n".join(current))

    prose_text = "\n".join(prose)
    numbers: set[str] = set()
    placed: set[tuple[str, str]] = set()
    section = ""
    order = 0
    for line in prose:
        heading = HEADING.match(line)
        if heading:
            order += 1
            section = f"{order}\t{heading.group(1)} {heading.group(2)}"
            continue
        body = LIST_NUMBER.sub("", line)
        body = URL.sub(" ", INLINE_CODE.sub(" ", body))
        for number in NUMBER.findall(body):
            numbers.add(number)
            placed.add((section, number))

    return {
        "frontmatter": frontmatter,
        "unclosed": unclosed,
        "headings": headings,
        "blocks": blocks,
        "inline": set(INLINE_CODE.findall(prose_text)),
        "urls": set(URL.findall(prose_text)),
        "numbers": numbers,
        "placed": placed,
        "table_rows": table_rows,
        "negations": len(NEGATION.findall(prose_text)),
    }


def compare(original: str, compressed: str, ok_missing: set[str] | None = None) -> tuple[list[str], list[str]]:
    """元と縮めた後を比べ、(不合格の理由, 注意) を返す。ok_missing は申告して消した数値。"""
    errors: list[str] = []
    warnings: list[str] = []
    ok_missing = ok_missing or set()
    a = split_parts(original)
    b = split_parts(compressed)
    a["numbers"] = a["numbers"] - ok_missing
    a["placed"] = {(s, n) for s, n in a["placed"] if n not in ok_missing}

    if a["unclosed"]:
        errors.append("元のファイルの設定欄（先頭の ---）が閉じていません。元を直してから縮めてください")
    elif a["frontmatter"] != b["frontmatter"]:
        errors.append("ファイル先頭の設定欄（--- の部分）が変わっています")
    if a["headings"] != b["headings"]:
        missing = [h for h in a["headings"] if h not in b["headings"]]
        added = [h for h in b["headings"] if h not in a["headings"]]
        detail = []
        if missing:
            detail.append("消えた見出し: " + " / ".join(missing))
        if added:
            detail.append("増えた見出し: " + " / ".join(added))
        if not detail:
            detail.append("順番が変わっています")
        errors.append("見出しが変わっています。" + "。".join(detail))
    if a["blocks"] != b["blocks"]:
        errors.append(
            f"コードの囲みが変わっています（元 {len(a['blocks'])} 個、後 {len(b['blocks'])} 個）。中身は一字も変えないでください"
        )
    for key, label in (("inline", "バッククォートの中身"), ("urls", "URL"), ("numbers", "数値")):
        lost = sorted(a[key] - b[key])
        if lost:
            errors.append(f"{label}が消えています: " + "、".join(lost[:10]) + (" ほか" if len(lost) > 10 else ""))
    for key, label in (("inline", "バッククォートの中身"), ("urls", "URL"), ("numbers", "数値")):
        new = sorted(b[key] - a[key])
        if new:
            errors.append(f"元にない{label}が増えています: " + "、".join(new[:10]))
    if a["headings"] == b["headings"]:
        # 見出しが変わったときは、見出しの変更として別に報告するので、ここでは見ない
        moved = sorted((s, n) for s, n in a["placed"] - b["placed"] if n in b["numbers"])
        if moved:
            where = "、".join(f"{n}（{s.split(chr(9), 1)[-1] if s else '見出しの前'}）" for s, n in moved[:10])
            errors.append(f"数値が別の見出しの下へ移っています: {where}")
    if a["table_rows"] != b["table_rows"]:
        errors.append(f"表の行数が変わっています（元 {a['table_rows']} 行、後 {b['table_rows']} 行）")
    if len(compressed) >= len(original):
        errors.append(f"短くなっていません（元 {len(original)} 文字、後 {len(compressed)} 文字）")
    if b["negations"] < a["negations"]:
        warnings.append(
            f"否定・限定の言葉が減っています（元 {a['negations']} 個、後 {b['negations']} 個）。意味が変わっていないか読み直してください"
        )
    return errors, warnings


def backup_dir() -> Path:
    base = os.environ.get("MIJIKAKU_BACKUP_DIR")
    if base:
        return Path(base)
    if os.name == "nt":
        root = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(root) / "mijikaku" / "backups"
    root = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(root) / "mijikaku" / "backups"


def cmd_backup(target: str) -> int:
    path = Path(target).resolve()
    if not path.is_file():
        print(f"ファイルが見つかりません: {path}", file=sys.stderr)
        return 2
    reason = refuse_reason(path, None)
    if reason:
        print(f"中止: {reason}", file=sys.stderr)
        return 2
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print("中止: UTF-8 の文章として読めません", file=sys.stderr)
        return 2
    reason = refuse_reason(path, text)
    if reason:
        print(f"中止: {reason}", file=sys.stderr)
        return 2
    try:
        return _make_backup(path, text)
    except OSError as exc:
        print(f"中止: 控えを書けません（{exc.strerror or exc}）", file=sys.stderr)
        return 2


def _make_backup(path: Path, text: str) -> int:
    digest = hashlib.sha256(str(path.parent).encode("utf-8")).hexdigest()[:8]
    folder = backup_dir() / f"{path.parent.name or 'root'}-{digest}"
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    used = [backup_key(p, path.name) for p in list_backups(folder, path.name)]
    seq = max((s for st, s in used if st == stamp), default=0) + 1
    dest = folder / (f"{path.name}.original-{stamp}" if seq == 1 else f"{path.name}.original-{stamp}-{seq}")
    while dest.exists():  # ツールの形式でない同名ファイルがあっても上書きしない
        seq += 1
        dest = folder / f"{path.name}.original-{stamp}-{seq}"
    shutil.copy2(path, dest)
    print(f"控え: {dest}")
    print(f"元の文字数: {len(text)}")
    print("この回の点検と、戻すときの元は、この控えです。")
    for old in prune_backups(folder, path.name, protect=dest):
        print(f"古い控えを消しました: {old.name}")
    first = list_backups(folder, path.name)[0]
    if first != dest:
        print(f"最初の控え: {first}")
    return 0


def backup_pattern(name: str) -> re.Pattern[str]:
    return re.compile(re.escape(name) + r"\.original-(\d{8}-\d{6})(?:-(\d+))?$")


def list_backups(folder: Path, name: str) -> list[Path]:
    """ツールが作った控えを、古い順に返す。
    前のバージョンの名前（日時なし）は一番古いものとして扱う。形式に合わないファイルは数えない。
    """
    pattern = backup_pattern(name)
    plain = folder / f"{name}.original"
    stamped = [p for p in folder.iterdir() if p.is_file() and pattern.match(p.name)] if folder.is_dir() else []
    stamped.sort(key=lambda p: backup_key(p, name))
    return ([plain] if plain.is_file() else []) + stamped


def backup_key(path: Path, name: str) -> tuple[str, int]:
    match = backup_pattern(name).match(path.name)
    if not match:
        return ("", 0)
    return (match.group(1), int(match.group(2) or 1))


KEEP_RECENT = 2


def prune_backups(folder: Path, name: str, protect: Path | None = None) -> list[Path]:
    """最初の控えと直近 KEEP_RECENT 個を残し、残りを消す。protect は必ず残す。消したものを返す。"""
    backups = list_backups(folder, name)
    if len(backups) <= KEEP_RECENT + 1:
        return []
    removed = [p for p in backups[1:-KEEP_RECENT] if protect is None or p.resolve() != protect.resolve()]
    for old in removed:
        old.unlink()
    return removed


def cmd_check(original: str, compressed: str, ok_missing: set[str] | None = None) -> int:
    a_path, b_path = Path(original), Path(compressed)
    for p in (a_path, b_path):
        if not p.is_file():
            print(f"ファイルが見つかりません: {p}", file=sys.stderr)
            return 2
    try:
        a = a_path.read_text(encoding="utf-8-sig")
        b = b_path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        print("中止: UTF-8 の文章として読めません", file=sys.stderr)
        return 2
    errors, warnings = compare(a, b, ok_missing)
    if ok_missing:
        print("申告して消した数値: " + "、".join(sorted(ok_missing)) + "（報告に書くこと）")
    for w in warnings:
        print(f"注意: {w}")
    if errors:
        for e in errors:
            print(f"不合格: {e}")
        return 1
    saved = len(a) - len(b)
    print(f"形の点検：合格。{len(a)} 文字から {len(b)} 文字に（{saved} 文字減、{saved * 100 // len(a)}%）")
    print("意味が同じかは確かめていません。")
    return 0


class QuietParser(argparse.ArgumentParser):
    def error(self, message):  # 英語の使い方は出さず、呼び出し側が日本語の使い方を出す
        raise ValueError(message)


def main(argv: list[str]) -> int:
    parser = QuietParser(add_help=False)
    sub = parser.add_subparsers(dest="command")
    backup = sub.add_parser("backup", add_help=False)
    backup.add_argument("file")
    check = sub.add_parser("check", add_help=False)
    check.add_argument("original")
    check.add_argument("compressed")
    check.add_argument("--ok-missing")
    try:
        args = parser.parse_args(argv[1:])
    except ValueError:
        args = None
    if args is None or args.command is None:
        print(__doc__, file=sys.stderr)
        return 2
    if args.command == "backup":
        return cmd_backup(args.file)
    allowed = None
    if args.ok_missing is not None:
        allowed = {v.strip() for v in args.ok_missing.split(",") if v.strip()}
        if not allowed:
            print("--ok-missing に数値がありません", file=sys.stderr)
            return 2
    return cmd_check(args.original, args.compressed, allowed)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
