import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))
import common  # noqa: E402
import measure  # noqa: E402
import score_fidelity  # noqa: E402

FAKE = Path(__file__).resolve().parent / "fake_claude.py"


def run_eval(kind, out_dir, mode="ok"):
    env = dict(
        os.environ,
        MIJIKAKU_EVAL_CMD=str(FAKE),
        MIJIKAKU_EVAL_OUT=str(out_dir),
        MIJIKAKU_EVAL_RETRY_SCALE="0",
        FAKE_CLAUDE_MODE=mode,
    )
    args = [sys.executable, str(ROOT / "evals" / "run.py")]
    if kind != "length":
        args.append(kind)
    return subprocess.run(args, capture_output=True, text=True, env=env)


class SystemPromptTest(unittest.TestCase):
    def test_arms_build_on_each_other(self):
        nashi = common.system_prompt("nashi")
        hitokoto = common.system_prompt("hitokoto")
        full = common.system_prompt("mijikaku")
        self.assertNotIn(common.CONTROL_PROMPT, nashi)
        self.assertTrue(hitokoto.startswith(nashi))
        self.assertTrue(full.startswith(hitokoto))
        self.assertIn("# mijikaku", full)
        self.assertNotIn("description:", full)


class RunTest(unittest.TestCase):
    def test_length_run_writes_complete_snapshot(self):
        with tempfile.TemporaryDirectory() as out:
            done = run_eval("length", out)
            self.assertEqual(done.returncode, 0, done.stderr)
            data = json.loads((Path(out) / "results.json").read_text(encoding="utf-8"))
            prompts = common.load_length_prompts()
            self.assertEqual(len(prompts), 20)
            common.validate_snapshot(data, prompts)
            report = measure.build_report(data)
            self.assertIn("スキル自身の効果", report)
            self.assertIn("読む秒数", report)
            self.assertIn("提供元の実測", report)
            # 代役は指示の文字数を入力として返すので、スキルを足した条件が最も多い
            first = [data["usage"][arm][0]["input_tokens"] for arm in common.ARMS]
            self.assertLess(first[0], first[1])
            self.assertLess(first[1], first[2])

    def test_failure_writes_partial_and_keeps_final_untouched(self):
        with tempfile.TemporaryDirectory() as out:
            for mode in ("error", "garbage"):
                done = run_eval("length", out, mode=mode)
                self.assertEqual(done.returncode, 1, mode)
                self.assertFalse((Path(out) / "results.json").exists())
                partial = json.loads((Path(out) / "results.partial.json").read_text(encoding="utf-8"))
                self.assertTrue(partial["metadata"]["partial"])
                with self.assertRaises(common.SnapshotError):
                    common.validate_snapshot(partial, common.load_length_prompts())

    def test_fidelity_run_matches_cases(self):
        with tempfile.TemporaryDirectory() as out:
            done = run_eval("fidelity", out)
            self.assertEqual(done.returncode, 0, done.stderr)
            data = json.loads((Path(out) / "fidelity.json").read_text(encoding="utf-8"))
            cases = common.load_fidelity_cases()
            common.validate_snapshot(data, [c["prompt"] for c in cases])


class SnapshotContractTest(unittest.TestCase):
    def make(self):
        prompts = ["質問1", "質問2"]
        return prompts, {
            "metadata": {"n_prompts": 2},
            "prompts": list(prompts),
            "arms": {arm: ["答え", "答え"] for arm in common.ARMS},
        }

    def test_valid(self):
        prompts, data = self.make()
        common.validate_snapshot(data, prompts)

    def test_rejects_broken_snapshots(self):
        prompts, base = self.make()
        broken = []
        d = json.loads(json.dumps(base)); d["arms"]["hitokoto"][1] = ""; broken.append(d)
        d = json.loads(json.dumps(base)); del d["arms"]["nashi"]; broken.append(d)
        d = json.loads(json.dumps(base)); d["prompts"][0] = "別の質問"; broken.append(d)
        d = json.loads(json.dumps(base)); d["metadata"]["n_prompts"] = 3; broken.append(d)
        d = json.loads(json.dumps(base)); d["usage"] = {arm: [{"input_tokens": -1, "output_tokens": 1}] * 2 for arm in common.ARMS}; broken.append(d)
        for data in broken:
            with self.assertRaises(common.SnapshotError):
                common.validate_snapshot(data, prompts)


class LabelTest(unittest.TestCase):
    def test_simple_runs_are_not_called_experiments(self):
        self.assertEqual(common.evidence_label({"metadata": {"method": "簡易: まとめて答えた"}}), "簡易計測")
        self.assertEqual(common.evidence_label({"metadata": {}}), "比較実験")

    def test_committed_snapshots_are_valid_and_labelled(self):
        snaps = ROOT / "evals" / "snapshots"
        pairs = [(snaps / "results.json", common.load_length_prompts()),
                 (snaps / "fidelity.json", [c["prompt"] for c in common.load_fidelity_cases()]),
                 (snaps / "0.2.0" / "results.json", common.load_length_prompts()),
                 (snaps / "0.2.0" / "fidelity.json", [c["prompt"] for c in common.load_fidelity_cases()])]
        for path, prompts in pairs:
            data = json.loads(path.read_text(encoding="utf-8"))
            common.validate_snapshot(data, prompts)
            self.assertEqual(common.evidence_label(data), "簡易計測", str(path))
            self.assertIn("簡易計測", measure.build_report(data) if "results" in path.name else "簡易計測")


class MeasureTest(unittest.TestCase):
    def test_reading_time_and_sentences(self):
        text = "はい、できます。" + "あ" * 50 + "。"
        self.assertEqual(measure.reading_seconds("あ" * 500), 60)
        self.assertEqual(measure.sentence_stats(text), {"first": 7, "longest": 50, "count": 2})
        self.assertEqual(measure.sentence_stats("  "), {"first": 0, "longest": 0, "count": 0})

    def test_reduction_math(self):
        self.assertEqual(measure.text_length("あ い\nう"), 3)
        self.assertEqual(measure.reductions([100, 200], [50, 200]), [50.0, 0.0])


class ScoreTest(unittest.TestCase):
    def test_scores_known_good_and_bad_answers(self):
        cases = common.load_fidelity_cases()
        good = [c["examples"]["pass"][0] for c in cases]
        bad = [c["examples"]["fail"][0] for c in cases]
        data = {"arms": {"nashi": bad, "hitokoto": good, "mijikaku": good}}
        result = score_fidelity.score(data, cases)
        self.assertEqual(result["nashi"]["passed"], 0)
        self.assertEqual(result["mijikaku"]["passed"], len(cases))
        self.assertEqual(len(result["nashi"]["failures"]), len(cases))
        self.assertIn("不合格", score_fidelity.build_report(result))


if __name__ == "__main__":
    unittest.main()
