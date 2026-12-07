#!/usr/bin/env python3
"""skills/mijikaku を、配布用の dist/mijikaku.skill（zip）にまとめる。"""
from __future__ import annotations

import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "skills" / "mijikaku"
OUTPUT = ROOT / "dist" / "mijikaku.skill"
SKIP_DIRS = {"__pycache__"}


def main() -> int:
    if not (SOURCE / "SKILL.md").is_file():
        print(f"SKILL.md が見つかりません: {SOURCE}", file=sys.stderr)
        return 1
    files = sorted(
        p for p in SOURCE.rglob("*")
        if p.is_file() and not (SKIP_DIRS & set(p.parts)) and p.suffix != ".pyc"
    )
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUTPUT, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, Path("mijikaku") / path.relative_to(SOURCE))
    print(f"{OUTPUT.relative_to(ROOT)}（{len(files)} ファイル）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
