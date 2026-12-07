#!/usr/bin/env python3
"""ロゴ・アイコン・ソーシャルプレビュー・README の例の画像を作り直す。

  python3 scripts/make_brand.py

文字は SVG のパスに変換する（GitHub は Web フォントを読まないため）。
使う書体:
  - Inter Display SemiBold（ロゴ）
  - Noto Sans CJK JP Medium / Bold（日本語）
書体の場所は環境変数 MIJIKAKU_FONT_INTER と MIJIKAKU_FONT_JP（.ttc）で変えられる。
PNG への変換に rsvg-convert を使う。

例の画像には、計測の記録（evals/snapshots/results.json）の実際の答えを使う。
"""
from __future__ import annotations

import json
import re
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTCollection, TTFont
except ImportError:
    sys.exit("fontTools が必要です: pip install fonttools")

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "brand"
IMAGES = ROOT / "docs" / "images"

INTER = os.environ.get("MIJIKAKU_FONT_INTER", "/usr/share/fonts/opentype/inter/InterDisplay-SemiBold.otf")
JP_DIR = os.environ.get("MIJIKAKU_FONT_JP_DIR", "/usr/share/fonts/opentype/noto")

INK, PAPER, RED, GRAY, LINE = "#141414", "#F6F5F1", "#D2372B", "#8C8A84", "#E2DFD7"

# 例に使う質問（evals/prompts/ja.txt の10問目）
EXAMPLE_INDEX = 9

_fonts: dict[str, TTFont] = {}


def font(key: str) -> TTFont:
    if key in _fonts:
        return _fonts[key]
    if key == "inter":
        path = Path(INTER)
        loaded = TTFont(path) if path.is_file() else None
    else:
        path = Path(JP_DIR) / f"NotoSansCJK-{key}.ttc"
        loaded = next((f for f in TTCollection(path).fonts if "JP" in f["name"].getDebugName(4)), None) if path.is_file() else None
    if loaded is None:
        sys.exit(f"書体が見つかりません: {path}")
    _fonts[key] = loaded
    return loaded


def advance(ch: str, key: str, size: float) -> float:
    f = font(key)
    name = f.getBestCmap().get(ord(ch))
    if name is None:
        sys.exit(f"書体 {key} に {ch!r} がありません")
    return f.getGlyphSet()[name].width * size / f["head"].unitsPerEm


def text_path(text: str, key: str, size: float, x: float, y: float, tracking: float = 0.0) -> tuple[str, float]:
    """文字列を SVG のパスにする。y はベースライン。(パス, 幅) を返す。"""
    f = font(key)
    cmap, glyphs, scale = f.getBestCmap(), f.getGlyphSet(), size / f["head"].unitsPerEm
    cursor, parts = 0.0, []
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            sys.exit(f"書体 {key} に {ch!r} がありません")
        pen = SVGPathPen(glyphs)
        glyphs[name].draw(TransformPen(pen, (scale, 0, 0, -scale, x + cursor, y)))
        parts.append(pen.getCommands())
        cursor += glyphs[name].width * scale + tracking
    return " ".join(p for p in parts if p), cursor - tracking


NO_LINE_START = "、。）」ーァィゥェォッャュョぁぃぅぇぉっゃゅょ"


def wrap(text: str, key: str, size: float, width: float) -> list[str]:
    """幅に収まるように行を分ける。英数字のまとまりは割らない。
    行頭に置けない文字（句読点・小さい仮名・長音）があふれたら、前の1字ごと次の行へ送る。
    """
    tokens = re.findall(r"[A-Za-z0-9.\-/_:%]+|.", text)
    lines: list[list[str]] = [[]]
    widths = [0.0]
    for tok in tokens:
        a = sum(advance(ch, key, size) for ch in tok)
        if lines[-1] and widths[-1] + a > width:
            if tok == " ":
                lines.append([]); widths.append(0.0)
                continue
            carry: list[str] = []
            if tok in NO_LINE_START and len(lines[-1]) > 1:
                carry = [lines[-1].pop()]
                widths[-1] -= sum(advance(ch, key, size) for ch in carry[0])
            lines.append(carry); widths.append(sum(advance(ch, key, size) for c in carry for ch in c))
        lines[-1].append(tok)
        widths[-1] += a
    return ["".join(line).rstrip() for line in lines if line]


def svg(w: float, h: float, body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">{body}</svg>\n'


def mark(x: float, baseline: float, size: float) -> tuple[str, float]:
    """ロゴの赤い句点。(SVG, 右端) を返す。"""
    r = size * 0.085
    cx = x + size * 0.08 + r
    cy = baseline - r - size * 0.01
    return f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="none" stroke="{RED}" stroke-width="{size * 0.045:.1f}"/>', cx + r


def icon(bg: str, fg: str, border: str) -> str:
    return svg(1024, 1024,
               f'<rect width="1024" height="1024" rx="228" fill="{bg}"/>'
               f'<rect x="6" y="6" width="1012" height="1012" rx="222" fill="none" stroke="{border}" stroke-width="12"/>'
               f'<rect x="236" y="474" width="380" height="76" rx="8" fill="{fg}"/>'
               f'<circle cx="736" cy="530" r="58" fill="none" stroke="{RED}" stroke-width="30"/>')


def wordmark(color: str, size: float = 120, pad: float = 4) -> str:
    baseline = size * 0.80 + pad
    d, w = text_path("mijikaku", "inter", size, pad, baseline, -1)
    m, right = mark(pad + w, baseline, size)
    return svg(right + size * 0.04 + pad, size + pad * 2, f'<path d="{d}" fill="{color}"/>{m}')


def social() -> str:
    size, baseline = 112, 330
    d, w = text_path("mijikaku", "inter", size, 120, baseline, -2)
    m, _ = mark(120 + w, baseline, size)
    s, _ = text_path("日本語の返事を、一文目で。", "Medium", 30, 124, 408)
    return svg(1280, 640, f'<rect width="1280" height="640" fill="{PAPER}"/><path d="{d}" fill="{INK}"/>{m}<path d="{s}" fill="{GRAY}"/>')


def example() -> str:
    """同じ質問への2つの答えを並べた画像。計測の記録から取る。"""
    data = json.loads((ROOT / "evals" / "snapshots" / "results.json").read_text(encoding="utf-8"))
    question = data["prompts"][EXAMPLE_INDEX]
    answers = [("「簡潔に答えてください。」だけ", data["arms"]["hitokoto"][EXAMPLE_INDEX]),
               ("mijikaku", data["arms"]["mijikaku"][EXAMPLE_INDEX])]
    W, pad, col_gap, top = 1280, 64, 40, 64
    col_w = (W - pad * 2 - col_gap) / 2
    body_size, line_h = 26, 44
    parts = [f'<rect width="{W}" height="__H__" fill="{PAPER}"/>']
    q, _ = text_path("Q. " + question, "Bold", 28, pad, top + 28)
    parts.append(f'<path d="{q}" fill="{INK}"/>')
    y0 = top + 28 + 56
    bottoms = []
    for i, (label, answer) in enumerate(answers):
        x = pad + i * (col_w + col_gap)
        inner = x + 32
        chars = len("".join(answer.split()))
        lab, _ = text_path(f"{label}　{chars}字", "Medium", 22, inner, y0 + 52)
        lines = wrap(answer.replace("\n", ""), "Medium", body_size, col_w - 64)
        y = y0 + 52 + 48
        texts = []
        for line in lines:
            t, _ = text_path(line, "Medium", body_size, inner, y + body_size * 0.85)
            texts.append(t)
            y += line_h
        bottom = y + 24
        bottoms.append(bottom)
        color = INK if i == 1 else "#5E5B55"
        accent = f'<rect x="{x}" y="{y0}" width="6" height="__CH{i}__" fill="{RED}"/>' if i == 1 else ""
        parts.append(f'<rect x="{x}" y="{y0}" width="{col_w:.0f}" height="__CH{i}__" rx="6" fill="#FFFFFF" stroke="{LINE}" stroke-width="2"/>{accent}'
                     f'<path d="{lab}" fill="{RED if i == 1 else GRAY}"/>' + "".join(f'<path d="{t}" fill="{color}"/>' for t in texts))
    card_h = max(bottoms) - y0
    note, _ = text_path("簡易計測の記録（evals/snapshots/results.json）から、そのまま引用。", "Medium", 18, pad, y0 + card_h + 44)
    parts.append(f'<path d="{note}" fill="{GRAY}"/>')
    H = y0 + card_h + 76
    out = "".join(parts).replace("__H__", f"{H:.0f}")
    for i in range(2):
        out = out.replace(f"__CH{i}__", f"{card_h:.0f}")
    return svg(W, H, out)


def to_png(src: Path, dest: Path, width: int | None = None) -> None:
    if not shutil.which("rsvg-convert"):
        sys.exit("rsvg-convert が必要です（librsvg）")
    args = ["rsvg-convert", "-o", str(dest), str(src)]
    if width:
        args[1:1] = ["-w", str(width)]
    subprocess.run(args, check=True)


def main() -> int:
    (BRAND / "logo").mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(parents=True, exist_ok=True)
    files = {
        BRAND / "app-icon.svg": icon(PAPER, INK, LINE),
        BRAND / "app-icon-dark.svg": icon(INK, PAPER, "#2E2E2E"),
        BRAND / "logo" / "mijikaku-wordmark-black.svg": wordmark(INK),
        BRAND / "logo" / "mijikaku-wordmark-white.svg": wordmark("#F2F2F2"),
        BRAND / "social-preview.svg": social(),
        IMAGES / "example.svg": example(),
    }
    for path, content in files.items():
        path.write_text(content, encoding="utf-8")
    to_png(BRAND / "app-icon.svg", BRAND / "app-icon-1024.png")
    to_png(BRAND / "social-preview.svg", BRAND / "social-preview.png")
    to_png(IMAGES / "example.svg", IMAGES / "example.png", 1280)
    (IMAGES / "example.svg").unlink()
    for path in sorted(list(BRAND.rglob("*")) + list(IMAGES.glob("*"))):
        if path.is_file():
            print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
