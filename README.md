<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/app-icon-dark.svg">
    <img src="brand/app-icon.svg" width="128" alt="mijikaku のアイコン">
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="brand/logo/mijikaku-wordmark-white.svg">
    <img src="brand/logo/mijikaku-wordmark-black.svg" height="48" alt="mijikaku">
  </picture>
</p>

<p align="center"><b>日本語の返事を、一文目で。</b><br>
中身を落とさず、読み手がすぐ判断できる形にする Agent Skill です。</p>

<p align="center">
  <a href="https://github.com/kajisho5/mijikaku/releases/latest"><b>ダウンロード</b></a> ·
  <a href="#入れ方">入れ方</a> ·
  <a href="docs/honest-numbers.md">正直な数字</a>
</p>

<p align="center">
  <a href="https://github.com/kajisho5/mijikaku/actions/workflows/test.yml"><img alt="テスト" src="https://github.com/kajisho5/mijikaku/actions/workflows/test.yml/badge.svg"></a>
  <a href="https://github.com/kajisho5/mijikaku/releases/latest"><img alt="最新のリリース" src="https://img.shields.io/github/v/release/kajisho5/mijikaku?label=release&color=141414"></a>
  <a href="LICENSE"><img alt="ライセンス" src="https://img.shields.io/badge/license-MIT-141414.svg"></a>
</p>

![同じ質問への答えを2つ並べた例。「簡潔に答えてください。」だけの答えは89字、mijikaku の答えは61字。](docs/images/example.png)

ものさしは文字数でもトークン数でもありません。読み手が「分かった、次はこうしよう」と決められるまでの時間です。スマホで読む人を前提にしています。

## 考え方

基準は2つです。

> **消す基準**：この文を消すと、読み手の判断か行動が変わるか。変わらないなら消す。
>
> **足す基準**：聞かれたこと以外は足さない。例外は、知らずに進むと取り消せない損をする話だけ。

そのうえで、3つのことをします。

| すること | 中身 |
|---|---|
| 型で答える | 「できる？」には「はい」「いいえ」、「どれ？」には選んだ1つ。一文目だけ読んで用が足りる形にする |
| 語順を直す | 日本語は結論が文末に来る。述語を前に出し、1文を40字前後にする |
| 畳む | 判断に要らない細部は書かずに手元に置き、「詳しく」と言われたら出す |

次のものは、短くしても必ず残します。

- 数値、単位、固有名詞、バージョン番号
- コード、コマンド、エラー文、URL（一字も変えません）
- 否定と限定（ない、だけ、以外、まで）
- 警告、未確認事項、事実と推測の区別

片言にはしません。です・ます体の読みやすい日本語のままです。

返事の速さは、話し方だけでは決まりません。会話のたびに読み込まれる設定・スキル・道具の説明文（荷物）も、待ち時間と費用になります。使っていない荷物を見直す手順も入っています。

## 入っているもの

スキルは1本です。普段読み込まれるのは `SKILL.md` だけで、残りは必要な場面でだけ開きます。

| ファイル | 開く場面 | 内容 |
|---|---|---|
| `SKILL.md` | いつも | 型で答える、語順を直す、聞かれていないことは足さない |
| `kikinaoshi.md` | 利用者に質問や操作を頼むとき | 聞き直しが起きる6つの原因と、そのつぶし方 |
| `yomu.md` | コマンド結果や下請けの報告を扱うとき | 読む前に絞る。行は書き換えず、元は残す |
| `shukusho.md` | 覚え書きを短くするとき | CLAUDE.md などを縮め、形が保たれたかをスクリプトで点検する |
| `nimotsu.md` | 設定やスキルの荷物を見直すとき | 毎回読み込まれるものを量り、使っていないものを1つずつ確かめて止める |

## 入れ方

### Claude アプリ

1. [リリースのページ](https://github.com/kajisho5/mijikaku/releases/latest) から `mijikaku.skill` をダウンロードします。
2. Claude のスキル追加画面で、そのファイルをアップロードします。

### Claude Code

このリポジトリの `skills/mijikaku` フォルダを、`~/.claude/skills/mijikaku` にコピーします。

## 使い方

入れると、返答が自動で変わります。合言葉で切り替えます。

| 合言葉 | 動き |
|---|---|
| 「詳しく」 | その返答だけ、省いた細部も出して必要な長さで書く |
| 「ふつうに話して」 | 以後このスキルを止める |
| 「短く」「mijikaku」 | 再開する |
| 「極短で」 | 一文目の答えと、消せない数値・否定・警告だけを返す |

設計書、コード、メール文などの成果物そのものは短くしません。セキュリティの警告と、取り消せない操作の前の確認は、普通の文章で書きます。

## 確かめ方

同じ質問を3通りで比べます。

| 条件 | モデルへの指示 |
|---|---|
| なし | 追加の指示なし |
| 一言だけ | 「簡潔に答えてください。」 |
| mijikaku | 一言 + このスキル |

スキル自身の効果は「mijikaku 対 一言だけ」で見ます。今のモデルは一言添えるだけでも短く答えるので、その分を差し引くためです。

見るものは3つです。

- 読む秒数（文字数からの見積もり）と、一文目・いちばん長い文の長さ
- 一文目で答えているか
- 数値・否定・警告などの中身が残っているか

```bash
# 読む時間の計測（モデルを呼びます。ログイン済みの claude コマンドが必要です）
python3 evals/run.py
python3 evals/measure.py

# 一文目と中身の検査
python3 evals/run.py fidelity
python3 evals/score_fidelity.py

# テスト（モデルは呼びません）
python3 -m unittest discover -s tests
```

詳しくは [evals/README.md](evals/README.md) を見てください。

簡易の計測では、「簡潔に」の一言だけと比べて、答えの文字数が中央値で25%と33%減りました（0.6.0 を2回）。0.5.0 の44%より小さく、「内容は削らない」を足した影響か、計測の揺れかは分かりません。最初に作った決まりでは、逆に63%長くなっていました。その経緯は [開発の経緯](docs/keii.md)、計測の弱点と向かない場面は [正直な数字](docs/honest-numbers.md) に書いています。

## ロゴと画像

`brand/` にアイコン、ロゴ、ソーシャルプレビュー、`docs/images/` に例の画像があります。作り直すときは `python3 scripts/make_brand.py` を実行します（fontTools と rsvg-convert が必要です）。例の画像は、計測の記録の実際の答えから作ります。

## ライセンス

[MIT](LICENSE)
