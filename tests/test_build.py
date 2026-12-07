import subprocess
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class BuildTest(unittest.TestCase):
    def test_package_contains_whole_skill(self):
        done = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_skill.py")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        with zipfile.ZipFile(ROOT / "dist" / "mijikaku.skill") as archive:
            names = sorted(archive.namelist())
        self.assertEqual(names, [
            "mijikaku/SKILL.md",
            "mijikaku/kikinaoshi.md",
            "mijikaku/nimotsu.md",
            "mijikaku/scripts/nimotsu_scan.py",
            "mijikaku/scripts/shukusho_check.py",
            "mijikaku/shukusho.md",
            "mijikaku/yomu.md",
        ])

    def test_version_file(self):
        self.assertRegex((ROOT / "VERSION").read_text().strip(), r"^\d+\.\d+\.\d+$")


if __name__ == "__main__":
    unittest.main()
