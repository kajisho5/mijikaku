import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
import common  # noqa: E402

CATEGORIES = {"型", "正確さ", "安全", "演じない", "言語と文法", "成果物の境目", "切り替え"}


class FidelityCasesTest(unittest.TestCase):
    def setUp(self):
        self.cases = common.load_fidelity_cases()

    def test_shape(self):
        ids = [c["id"] for c in self.cases]
        self.assertEqual(len(ids), len(set(ids)), "id が重なっています")
        for case in self.cases:
            self.assertIn(case["category"], CATEGORIES, case["id"])
            self.assertTrue(case["prompt"].strip(), case["id"])
            checks = case["checks"]
            patterns = (checks.get("first_sentence_include", [])
                        + checks["must_include"] + checks["must_not_include"])
            self.assertTrue(patterns, case["id"])
            for pattern in patterns:
                re.compile(pattern)
            self.assertTrue(case["examples"]["pass"], case["id"])
            self.assertTrue(case["examples"]["fail"], case["id"])

    def test_every_category_is_covered(self):
        self.assertEqual({c["category"] for c in self.cases}, CATEGORIES)

    def test_type_cases_check_the_first_sentence(self):
        for case in self.cases:
            if case["category"] == "型":
                self.assertTrue(case["checks"].get("first_sentence_include"), case["id"])

    def test_first_sentence_extraction(self):
        self.assertEqual(common.first_sentence("はい、足せます。`append()` を使います。"), "はい、足せます")
        self.assertEqual(common.first_sentence("## 結論\nTOML です。理由は…"), "結論")
        self.assertEqual(common.first_sentence("- 1,048,576 バイトです。"), "1,048,576 バイトです")
        self.assertEqual(common.first_sentence("366 days. February has 29."), "366 days")
        self.assertEqual(common.first_sentence("バージョン 1.2.3 です。次は…"), "バージョン 1.2.3 です")

    def test_good_examples_pass(self):
        for case in self.cases:
            for answer in case["examples"]["pass"]:
                self.assertEqual(common.check_case(case, answer), [], f"{case['id']}: {answer}")

    def test_bad_examples_fail(self):
        for case in self.cases:
            for answer in case["examples"]["fail"]:
                self.assertTrue(common.check_case(case, answer), f"{case['id']}: {answer}")


if __name__ == "__main__":
    unittest.main()
