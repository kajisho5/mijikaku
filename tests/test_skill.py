import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "mijikaku"
SKILL = SKILL_DIR / "SKILL.md"
# 大きさの上限（文字数）。バージョン 0.6.1 の実測：本文 約2,090字、全体 約29,600字
BODY_LIMIT = 2150
PACKAGE_LIMIT = 29700
FORBIDDEN = chr(0x7248)  # 「バージョン」と書く決まりの字


def split_frontmatter(text):
    assert text.startswith("---\n")
    end = text.index("\n---\n", 4)
    return text[4:end], text[end + 5:]


class SkillFileTest(unittest.TestCase):
    def setUp(self):
        self.front, self.body = split_frontmatter(SKILL.read_text(encoding="utf-8"))

    def test_name_matches_folder(self):
        self.assertRegex(self.front, r"(?m)^name: mijikaku$")

    def test_description_is_valid(self):
        match = re.search(r"(?m)^description: (.+)$", self.front)
        self.assertIsNotNone(match)
        description = match.group(1)
        self.assertLessEqual(len(description), 1024)
        self.assertNotIn("<", description)
        self.assertNotIn(">", description)

    def test_description_is_short(self):
        # 説明文は毎回読み込まれる荷物。短く保ち、呼ばれるきっかけの一言は残す
        description = re.search(r"(?m)^description: (.+)$", self.front).group(1)
        self.assertLessEqual(len(description), 120, f"説明文が {len(description)} 字あります")
        self.assertIn("毎回使う", description)
        # 「詳しく」は止める合言葉ではない。本文と食い違わないように
        self.assertNotIn("詳しく", description)
        self.assertIn("ふつうに", description)

    def test_switches_have_scope(self):
        self.assertIn("「極短で」：その返答だけ", self.body)
        self.assertIn("最後に言われたもの", self.body)

    def test_ultra_short_example_follows_own_rules(self):
        block = self.body[self.body.index("同じ完了報告の例"):]
        block = block[:block.index("\n\n", block.index("極短"))]
        self.assertNotRegex(block, "→|⇒|➡")
        self.assertEqual(block.count("直しました"), 2)

    def test_body_stays_small(self):
        # 決まり自体が毎回の入力を使う。上限を上げるときは、理由を docs/keii.md に書く
        self.assertLessEqual(len(self.body), BODY_LIMIT, f"本文が {len(self.body)} 字あります（上限 {BODY_LIMIT}）")

    def test_package_stays_small(self):
        # 直すたびに増えるのを止める。増やすなら同じだけ削るか、理由を docs/keii.md に書いて上限を上げる
        sizes = {str(f.relative_to(SKILL_DIR)): len(f.read_text(encoding="utf-8"))
                 for f in sorted(SKILL_DIR.rglob("*")) if f.is_file() and "__pycache__" not in f.parts}
        total = sum(sizes.values())
        detail = "、".join(f"{name} {n}" for name, n in sizes.items())
        self.assertLessEqual(total, PACKAGE_LIMIT, f"スキル全体が {total} 字あります（上限 {PACKAGE_LIMIT}）: {detail}")

    def test_linked_files_exist(self):
        links = re.findall(r"\]\(([^)]+\.md)\)", self.body)
        self.assertEqual(sorted(links), ["kikinaoshi.md", "nimotsu.md", "shukusho.md", "yomu.md"])
        for link in links:
            self.assertTrue((SKILL_DIR / link).is_file(), link)

    def test_safety_rules_are_present(self):
        for phrase in ("否定と限定", "警告", "未確認事項", "普通の文章で書く場面", "取り消せない操作", "事実・推測・未確認", "一字も変えない", "足す基準", "聞かれていない"):
            self.assertIn(phrase, self.body)

    def test_script_mentioned_in_shukusho_exists(self):
        text = (SKILL_DIR / "shukusho.md").read_text(encoding="utf-8")
        self.assertIn("scripts/shukusho_check.py", text)
        self.assertTrue((SKILL_DIR / "scripts" / "shukusho_check.py").is_file())


class WordingTest(unittest.TestCase):
    def test_other_project_names_are_not_used(self):
        # このリポジトリは独自の作品。ほかの作品の名前を持ち込まない
        banned = ["cave" + "man", "brus" + "see"]
        targets = [p for p in ROOT.rglob("*") if p.is_file() and ".git" not in p.parts
                   and "dist" not in p.parts and "__pycache__" not in p.parts]
        for path in targets:
            text = path.read_text(encoding="utf-8", errors="ignore").lower()
            for word in banned:
                self.assertNotIn(word, text, str(path.relative_to(ROOT)))

    def test_forbidden_character_is_not_used(self):
        targets = [p for p in ROOT.rglob("*") if p.suffix in {".md", ".py", ".json", ".txt", ".yml"}
                   and ".git" not in p.parts and "snapshots" not in p.parts]
        self.assertTrue(targets)
        for path in targets:
            self.assertNotIn(FORBIDDEN, path.read_text(encoding="utf-8"), str(path.relative_to(ROOT)))


if __name__ == "__main__":
    unittest.main()
