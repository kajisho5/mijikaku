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

    def test_added_number_fails(self):
        a = "# 開店\n\n釣り銭は、必ず 30 枚まで数えるようにしてください。\n"
        b = "# 開店\n\n釣り銭は 30 枚まで。手数料 999999円。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("元にない数値" in e and "999999" in e for e in errors), errors)

    def test_year_at_line_start_is_a_value(self):
        a = "# 計画\n\n2026. 年度の目標を、きちんと確かめるようにしてください。\n"
        b = "# 計画\n\n年度の目標を確かめる。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("数値が消えています" in e and "2026" in e for e in errors), errors)

    def test_loss_and_move_reported_together(self):
        a = "# 開店\n\n釣り銭は 30 枚、両替は 5 回までとしてください。\n\n# 閉店\n\n売上を必ず確かめるようにしてください。\n"
        b = "# 開店\n\n釣り銭を数える。\n\n# 閉店\n\n売上は 30 枚で確かめる。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("数値が消えています" in e for e in errors), errors)
        self.assertTrue(any("別の見出し" in e for e in errors), errors)

    def test_same_heading_twice_is_told_apart(self):
        a = "# 手順\n\n準備は 3 分かかりますので、注意してください。\n\n# 手順\n\n片付けをきちんと行ってください。\n"
        b = "# 手順\n\n準備する。\n\n# 手順\n\n片付けは 3 分。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("別の見出し" in e for e in errors), errors)

    def test_heading_rename_is_not_reported_as_move(self):
        a = "# 開店\n\n釣り銭は、必ず 30 枚まで数えるようにしてください。\n"
        b = "# 開店前\n\n釣り銭は 30 枚まで。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("見出し" in e for e in errors), errors)
        self.assertFalse(any("別の見出し" in e for e in errors), errors)

    def test_declared_missing_numbers_pass(self):
        a = "# 確認\n\n例1：ケーブルを確認してください。\n例2：入力切替を確認してください。\n例3：電源を確認してください。\n"
        b = "# 確認\n\nケーブル、入力切替、電源を確認する。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("数値が消えています" in e for e in errors), errors)
        errors, _ = sc.compare(a, b, {"1", "2", "3"})
        self.assertEqual(errors, [])
        errors, _ = sc.compare(a, b, {"1", "2"})
        self.assertTrue(any("数値が消えています: 3" in e for e in errors), errors)

    def test_swapped_date_fails(self):
        a = "# 期限\n\n締切は 2026-12-07 です。必ず守るようにしてください。\n"
        b = "# 期限\n\n締切は 2026-07-12。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("2026-12-07" in e for e in errors), errors)

    def test_amount_at_line_start_is_a_value(self):
        a = "# 料金\n\n500. 円の手数料がかかりますので、ご注意ください。\n"
        b = "# 料金\n\n600. 円の手数料。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("500" in e for e in errors), errors)

    def test_duplicate_number_may_be_merged(self):
        a = "# 料金\n\n- 入場は 5000 円です。\n- 入場料は、5000 円となっております。\n"
        b = "# 料金\n\n- 入場は 5000 円。\n"
        errors, _ = sc.compare(a, b)
        self.assertEqual(errors, [])

    def test_unclosed_original_frontmatter_is_named(self):
        a = "---\ntitle: 見本\n\n# 見出し\n\n本文を、丁寧に、書いておきます。\n"
        b = "---\ntitle: 見本\n\n# 見出し\n\n本文。\n"
        errors, _ = sc.compare(a, b)
        self.assertTrue(any("元のファイルの設定欄" in e for e in errors), errors)

    def test_one_line_fence_is_not_a_block(self):
        a = "# 例\n\n```code```\n\n期限は 30 日です。必ず守るようにしてください。\n"
        b = "# 例\n\n```code```\n\n期限は 30 日。\n"
        self.assertEqual(sc.compare(a, b)[0], [])
        c = "# 例\n\n```code```\n\n期限を守る。\n"
        self.assertTrue(any("30" in e for e in sc.compare(a, c)[0]))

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

    def test_stray_files_are_not_backups(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "note.md.original-0").write_text("手で置いた", encoding="utf-8")
            for n in ("20261207-100000", "20261207-110000", "20261207-120000", "20261207-130000"):
                (folder / f"note.md.original-{n}").write_text(n, encoding="utf-8")
            removed = sc.prune_backups(folder, "note.md")
            self.assertEqual([p.name for p in removed], ["note.md.original-20261207-110000"])
            self.assertTrue((folder / "note.md.original-0").exists())
            self.assertTrue((folder / "note.md.original-20261207-100000").exists())

    def test_protected_backup_survives(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            names = ["20261207-100000", "20261207-110000-1", "20261207-110000", "20261207-120000"]
            for n in names:
                (folder / f"memo.md.original-{n}").write_text(n, encoding="utf-8")
            protect = folder / "memo.md.original-20261207-110000"
            removed = sc.prune_backups(folder, "memo.md", protect=protect)
            self.assertTrue(protect.exists())
            self.assertNotIn(protect, removed)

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

    def test_rapid_backups_keep_the_newest(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            target = Path(work) / "note.md"
            target.write_text(ORIGINAL, encoding="utf-8")
            made = []
            for _ in range(12):
                done = self.run_script("backup", str(target), backup_dir=backups)
                self.assertEqual(done.returncode, 0, done.stderr)
                path = Path(done.stdout.splitlines()[0].split("控え: ", 1)[1])
                self.assertTrue(path.exists(), f"作った控えが消えています: {path.name}")
                made.append(path)
            left = sorted(p.name for p in Path(backups).rglob("note.md.original-*"))
            self.assertEqual(len(left), 3)
            self.assertIn(made[0].name, left)
            self.assertIn(made[-1].name, left)
            self.assertIn(made[-2].name, left)

    def test_bom_is_ignored(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            a = Path(work) / "a.md"; a.write_bytes("\ufeff".encode() + ORIGINAL.encode())
            b = Path(work) / "b.md"; b.write_text(COMPRESSED, encoding="utf-8")
            done = self.run_script("check", str(a), str(b), backup_dir=backups)
            self.assertEqual(done.returncode, 0, done.stdout)

    def test_ok_missing_is_shown(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            a = Path(work) / "a.md"; a.write_text(ORIGINAL, encoding="utf-8")
            b = Path(work) / "b.md"; b.write_text(COMPRESSED.replace("30 秒", "しばらく"), encoding="utf-8")
            done = self.run_script("check", str(a), str(b), "--ok-missing", "30", backup_dir=backups)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertIn("申告して消した数値: 30", done.stdout)

    def test_ok_missing_before_files_and_empty_value(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            a = Path(work) / "a.md"; a.write_text(ORIGINAL, encoding="utf-8")
            b = Path(work) / "b.md"; b.write_text(COMPRESSED.replace("30 秒", "しばらく"), encoding="utf-8")
            done = self.run_script("check", "--ok-missing", "30", str(a), str(b), backup_dir=backups)
            self.assertEqual(done.returncode, 0, done.stdout)
            empty = self.run_script("check", str(a), str(b), "--ok-missing", "", backup_dir=backups)
            self.assertEqual(empty.returncode, 2)
            self.assertIn("数値がありません", empty.stderr)

    def test_unknown_arguments_show_usage(self):
        with tempfile.TemporaryDirectory() as backups:
            done = self.run_script("check", "only-one", backup_dir=backups)
        self.assertEqual(done.returncode, 2)
        self.assertIn("使い方", done.stderr)
        self.assertNotIn("Traceback", done.stderr)

    def test_backup_write_error_is_reported(self):
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "note.md"; target.write_text(ORIGINAL, encoding="utf-8")
            blocker = Path(work) / "not-a-folder"; blocker.write_text("x", encoding="utf-8")
            done = self.run_script("backup", str(target), backup_dir=blocker)
            self.assertEqual(done.returncode, 2)
            self.assertIn("控えを書けません", done.stderr)
            self.assertNotIn("Traceback", done.stderr)

    def test_check_rejects_non_utf8(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            a = Path(work) / "a.md"; a.write_text(ORIGINAL, encoding="utf-8")
            b = Path(work) / "b.md"; b.write_bytes(b"\xff\xfe\x00")
            done = self.run_script("check", str(a), str(b), backup_dir=backups)
            self.assertEqual(done.returncode, 2)
            self.assertIn("UTF-8", done.stderr)
            self.assertNotIn("Traceback", done.stderr)

    def test_backup_refuses_secret_file(self):
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as backups:
            target = Path(work) / "memo.md"
            target.write_text("token ghp_" + "a" * 36, encoding="utf-8")
            done = self.run_script("backup", str(target), backup_dir=backups)
            self.assertEqual(done.returncode, 2)
            self.assertEqual(list(Path(backups).rglob("*.original")), [])


if __name__ == "__main__":
    unittest.main()
