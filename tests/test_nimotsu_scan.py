import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "mijikaku" / "scripts" / "nimotsu_scan.py"
sys.path.insert(0, str(SCRIPT.parent))
import nimotsu_scan as ns  # noqa: E402


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SkillListingTest(unittest.TestCase):
    def test_single_line(self):
        text = "---\nname: sample\ndescription: 見本の説明\n---\n本文は数えない"
        self.assertEqual(ns.skill_listing(text), ("sample", "見本の説明"))

    def test_folded_description(self):
        text = "---\nname: sample\ndescription: >\n  一行目\n  二行目\nlicense: MIT\n---\n"
        self.assertEqual(ns.skill_listing(text), ("sample", "一行目 二行目"))

    def test_no_frontmatter(self):
        self.assertEqual(ns.skill_listing("# ただの文章"), ns.REASON_NO_FRONTMATTER)
        self.assertEqual(ns.skill_listing("---\nlicense: MIT\n---\n"), ns.REASON_NO_FIELDS)

    def test_quotes_escapes_and_comments(self):
        self.assertEqual(ns.skill_listing('---\nname: "a|b"\ndescription: "say \\"hi\\""\n---\n'), ("a|b", 'say "hi"'))
        self.assertEqual(ns.skill_listing("---\nname: x\ndescription: 本文 # メモ\n---\n"), ("x", "本文"))
        self.assertEqual(ns.skill_listing('---\nname: x\ndescription: "一行目\n  二行目"\n---\n'), ("x", "一行目 二行目"))

    def test_unclosed_frontmatter_is_not_counted(self):
        self.assertEqual(ns.skill_listing("---\nname: x\n\n本文\n  name: 偽\n"), ns.REASON_NO_FRONTMATTER)

    def test_block_description_with_blank_line(self):
        text = "---\nname: sample\ndescription: >\n  一段落目\n\n  二段落目\nlicense: MIT\n---\n"
        self.assertEqual(ns.skill_listing(text), ("sample", "一段落目 二段落目"))


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.user = Path(self.tmp.name) / "home" / ".claude"
        self.project = Path(self.tmp.name) / "project"
        write(self.user / "CLAUDE.md", "あ" * 300)
        write(self.project / "CLAUDE.md", "い" * 50)
        write(self.project / "AGENTS.md", "う" * 20)
        write(self.user / "skills" / "big" / "SKILL.md", "---\nname: big\ndescription: " + "え" * 97 + "\n---\n" + "本文" * 500)
        write(self.project / ".claude" / "skills" / "small" / "SKILL.md", "---\nname: small\ndescription: 短い\n---\n")
        write(self.user / "skills" / "broken" / "SKILL.md", "設定欄がない")

    def tearDown(self):
        self.tmp.cleanup()

    def test_items_sorted_by_size(self):
        items = ns.scan(self.user, self.project)
        self.assertEqual(
            [(i["name"].split("/")[-1], i["chars"]) for i in items],
            [("CLAUDE.md", 300), ("big", 100), ("CLAUDE.md", 50), ("AGENTS.md", 20), ("small", 7), ("broken", None)],
        )
        self.assertEqual(items[1]["kind"], "スキルの説明文")
        self.assertEqual(items[2]["where"], "プロジェクト用")

    def test_report(self):
        report = ns.build_report(ns.scan(self.user, self.project))
        self.assertIn("合計: 477 文字（5 件）", report)
        self.assertIn(ns.REASON_NO_FRONTMATTER, report)
        self.assertIn("数えられなかったもの: 1 件", report)
        self.assertIn("トークン数ではありません", report)

    def test_empty(self):
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        self.assertIn("見つかりませんでした", ns.build_report(ns.scan(empty, empty)))

    def test_command_line_reads_only(self):
        before = sorted(str(p) for p in Path(self.tmp.name).rglob("*"))
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.user))
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.project)], capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| big | スキルの説明文 | 利用者用 | 100 |", done.stdout)
        self.assertEqual(before, sorted(str(p) for p in Path(self.tmp.name).rglob("*")))
        missing = subprocess.run([sys.executable, str(SCRIPT), str(self.project / "nai")], capture_output=True, text=True, env=env)
        self.assertEqual(missing.returncode, 2)

    def test_extra_dir(self):
        extra = Path(self.tmp.name) / "other-agent"
        write(extra / "notes" / "SKILL.md", "---\nname: notes\ndescription: 別の場所のスキル\n---\n")
        write(extra / "AGENTS.md", "お" * 40)
        items = ns.scan(self.user, self.project, [extra])
        found = {(i["name"].split("/")[-1], i["where"]) for i in items}
        self.assertIn(("notes", "追加"), found)
        self.assertIn(("AGENTS.md", "追加"), found)
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.user))
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.project), "--extra-dir", str(extra)],
                              capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| notes | スキルの説明文 | 追加 |", done.stdout)

    def test_bom_is_ignored(self):
        path = self.user / "skills" / "bom" / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_bytes("\ufeff---\nname: bom\ndescription: 先頭に BOM\n---\n".encode("utf-8"))
        items = {i["name"]: i for i in ns.scan(self.user, self.project)}
        self.assertEqual(items["bom"]["chars"], len("bom") + len("先頭に BOM"))

    def test_skill_folder_itself_and_missing_extra(self):
        skill = Path(self.tmp.name) / "one-skill"
        write(skill / "SKILL.md", "---\nname: one\ndescription: 単体\n---\n")
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.user))
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.project), "--extra-dir", str(skill),
                               "--extra-dir", str(Path(self.tmp.name) / "nai")], capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("| one | スキルの説明文 | 追加 | 5 |", done.stdout)
        self.assertIn("飛ばします", done.stdout)

    def test_name_fallback_pipe_and_deep_files(self):
        write(self.user / "skills" / "noname" / "SKILL.md", "---\ndescription: 名前なし\n---\n")
        write(self.user / "skills" / "pipe" / "SKILL.md", "---\nname: a|b\ndescription: x\n---\n")
        write(self.user / "skills" / "bundle" / "inner" / "SKILL.md", "---\nname: inner\ndescription: 深い\n---\n")
        (self.user / "skills" / "dir" / "SKILL.md").mkdir(parents=True)
        items = ns.scan(self.user, self.project)
        named = {i["name"]: i for i in items if i.get("kind") != "note"}
        self.assertEqual(named["noname"]["chars"], len("noname") + len("名前なし"))
        self.assertEqual(named["dir"]["reason"], ns.REASON_NOT_FILE)
        report = ns.build_report(items)
        self.assertIn("a\\|b", report)
        self.assertIn("SKILL.md が 1 件ありました", report)
        self.assertNotIn("| inner |", report)

    def test_warns_when_claude_code_folder_is_missing(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(Path(self.tmp.name) / "nai"))
        done = subprocess.run([sys.executable, str(SCRIPT), str(self.project)], capture_output=True, text=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("--extra-dir", done.stdout)


if __name__ == "__main__":
    unittest.main()
