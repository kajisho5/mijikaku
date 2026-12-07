import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "mijikaku" / "scripts" / "shukusho_check.py"
sys.path.insert(0, str(SCRIPT.parent))
import shukusho_check as sc  # noqa: E402

ORIGINAL = """---
title: 架空商店の作業メモ
---

# 決まり

開店の前には、必ずレジの釣り銭を数えるようにしてください。これは閉店時の計算違いを防ぐために重要です。
待ち時間は 30 秒までとし、それ以上は待たないでください。

```bash
python3 count.py --drawer=1
```

## 連絡先

詳しくは https://example.com/docs を見てください。設定は `config/app.toml` にあります。
"""

COMPRESSED = """---
title: 架空商店の作業メモ
---

# 決まり

開店の前にレジの釣り銭を数える。閉店時の計算違いを防ぐため。
待ち時間は 30 秒まで。それ以上は待たない。

```bash
python3 count.py --drawer=1
```

## 連絡先

詳細は https://example.com/docs 。設定は `config/app.toml`。
"""


class CompareTest(unittest.TestCase):
    def test_good_compression_passes(self):
        errors, warnings = sc.compare(ORIGINAL, COMPRESSED)
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def assertFails(self, changed, keyword):
        errors, _ = sc.compare(ORIGINAL, changed)
        self.assertTrue(any(keyword in e for e in errors), errors)

    def test_heading_change_fails(self):
        self.assertFails(COMPRESSED.replace("## 連絡先", "## 問い合わせ"), "見出し")

    def test_code_block_change_fails(self):
        self.assertFails(COMPRESSED.replace("--drawer=1", ""), "コードの囲み")

    def test_lost_number_fails(self):
        self.assertFails(COMPRESSED.replace("30 秒", "数十秒"), "数値")

    def test_lost_url_fails(self):
        self.assertFails(COMPRESSED.replace("https://example.com/docs", "手引き"), "URL")

    def test_lost_inline_code_fails(self):
        self.assertFails(COMPRESSED.replace("`config/app.toml`", "設定ファイル"), "バッククォート")

    def test_frontmatter_change_fails(self):
        self.assertFails(COMPRESSED.replace("架空商店の作業メモ", "メモ"), "設定欄")

    def test_not_shorter_fails(self):
        self.assertFails(ORIGINAL, "短くなっていません")

    def test_lost_negation_warns(self):
        changed = COMPRESSED.replace("それ以上は待たない。", "")
        _, warnings = sc.compare(ORIGINAL, changed)
        self.assertTrue(any("否定" in w for w in warnings), warnings)

    def test_number_moved_to_another_section_fails(self):
        a = "# 開店\n\n釣り銭は 30 枚まで数える。\n\n# 閉店\n\n売上は 2 回確かめる。\n"
        b = "# 開店\n\n釣り銭を数える。\n\n# 閉店\n\n売上は 2 回、30 枚まで確かめる。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("別の見出し" in e for e in errors), errors)

    def test_number_in_same_section_passes(self):
        a = "# 開店\n\n釣り銭は、必ず 30 枚まで数えるようにしてください。\n"
        b = "# 開店\n\n釣り銭は 30 枚まで数える。\n"
        errors, _ = sc.compare(a, b)
        self.assertEqual(errors, [])

    def test_list_numbers_are_not_counted_as_values(self):
        a = "# 手順\n\n1. 最初にとても丁寧に準備をします\n2. 次に実行します\n"
        b = "# 手順\n\n- 準備する\n- 実行する\n"
        errors, _ = sc.compare(a, b)
        self.assertEqual(errors, [])


class RefuseTest(unittest.TestCase):
    def test_secret_like_names(self):
        for name in (".env", ".env.local", "credentials.md", "my-secrets.txt", "id_rsa"):
            self.assertIsNotNone(sc.refuse_reason(Path(name), None), name)

    def test_code_and_config_files(self):
        for name in ("app.py", "settings.json", "deploy.yml"):
            self.assertIsNotNone(sc.refuse_reason(Path(name), None), name)

    def test_secret_content(self):
        samples = [
            "-----BEGIN RSA PRIVATE KEY-----\nabc",
            "key: AKIA" + "ABCDEFGHIJKLMNOP",
            "token ghp_" + "a" * 36,
            "sk-ant-" + "b" * 30,
        ]
        for text in samples:
            self.assertIsNotNone(sc.refuse_reason(Path("memo.md"), text), text[:20])

    def test_ordinary_note_is_accepted(self):
        self.assertIsNone(sc.refuse_reason(Path("CLAUDE.md"), ORIGINAL))
        self.assertIsNone(sc.refuse_reason(Path("TODO"), "やること"))


class BackupGenerationTest(unittest.TestCase):
    def test_keeps_first_and_two_recent(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "CLAUDE.md.original").write_text("前のバージョンで作った控え", encoding="utf-8")
            names = ["20261207-100000", "20261207-110000", "20261207-120000", "20261207-120000-2"]
            for name in names:
                (folder / f"CLAUDE.md.original-{name}").write_text(name, encoding="utf-8")
            (folder / "OTHER.md.original-20261207-090000").write_text("別のファイル", encoding="utf-8")
            removed = sc.prune_backups(folder, "CLAUDE.md")
            self.assertEqual(sorted(p.name for p in removed),
                             ["CLAUDE.md.original-20261207-100000", "CLAUDE.md.original-20261207-110000"])
            left = sorted(p.name for p in folder.iterdir())
            self.assertEqual(left, ["CLAUDE.md.original", "CLAUDE.md.original-20261207-120000",
                                    "CLAUDE.md.original-20261207-120000-2", "OTHER.md.original-20261207-090000"])

    def test_first_stamped_backup_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for i in range(5):
                (folder / f"memo.md.original-20261207-1{i}0000").write_text(str(i), encoding="utf-8")
            sc.prune_backups(folder, "memo.md")
            left = sorted(p.name for p in folder.iterdir())
            self.assertEqual(left, ["memo.md.original-20261207-100000", "memo.md.original-20261207-130000",
                                    "memo.md.original-20261207-140000"])

    def test_few_backups_are_untouched(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            for i in range(3):
                (folder / f"memo.md.original-20261207-1{i}0000").write_text(str(i), encoding="utf-8")
            self.assertEqual(sc.prune_backups(folder, "memo.md"), [])
            self.assertEqual(len(list(folder.iterdir())), 3)


class CommandLineTest(unittest.TestCase):
    def run_script(self, *args, backup_dir):
        env = dict(os.environ, MIJIKAKU_BACKUP_DIR=str(backup_dir))
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=env)

    def test_backup_then_check(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            target = Path(work) / "CLAUDE.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            done = self.run_script("backup", str(target), backup_dir=backups)
            self.assertEqual(done.returncode, 0, done.stderr)
            copies = list(Path(backups).rglob("CLAUDE.md.original-*"))
            self.assertEqual(len(copies), 1)
            self.assertEqual(copies[0].read_text(encoding="utf-8"), ORIGINAL)
            self.assertNotIn(Path(work), copies[0].parents)

            again = self.run_script("backup", str(target), backup_dir=backups)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(len(list(Path(backups).rglob("CLAUDE.md.original-*"))), 2)

            target.write_text(COMPRESSED, encoding="utf-8")
            ok = self.run_script("check", str(copies[0]), str(target), backup_dir=backups)
            self.assertEqual(ok.returncode, 0, ok.stdout)
            self.assertIn("形の点検：合格", ok.stdout)

            target.write_text(COMPRESSED.replace("30 秒", "しばらく"), encoding="utf-8")
            bad = self.run_script("check", str(copies[0]), str(target), backup_dir=backups)
            self.assertEqual(bad.returncode, 1)
            self.assertIn("不合格", bad.stdout)

    def test_backup_refuses_secret_file(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            target = Path(work) / "memo.md"
            target.write_text("token ghp_" + "a" * 36, encoding="utf-8")
            done = self.run_script("backup", str(target), backup_dir=backups)
            self.assertEqual(done.returncode, 2)
            self.assertEqual(list(Path(backups).rglob("*.original")), [])


if __name__ == "__main__":
    unittest.main()
