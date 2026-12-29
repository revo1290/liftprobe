"""Exercise the public CLI without importing implementation details."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
CLI = Path(os.environ.get("LIFTPROBE_CLI", ROOT / "skills/liftprobe/scripts/liftprobe.py"))


def sample(name="api"):
    return json.loads((ROOT / f"examples/{name}.json").read_text(encoding="utf-8"))


def run(raw, *args):
    return subprocess.run(
        [sys.executable, "-I", str(CLI), "-", *args],
        input=raw, capture_output=True, text=True, encoding="utf-8", timeout=10,
    )


def score(data):
    output = run(json.dumps(data), "--json")
    if output.returncode != 0:
        raise AssertionError(output.stderr)
    return json.loads(output.stdout)


class Outcomes(unittest.TestCase):
    def test_gain_does_not_hide_regression_or_unsolved_work(self):
        result = score(sample())
        self.assertEqual(result["totals"]["baseline"]["pass_pct"], 40)
        self.assertEqual(result["totals"]["candidate"]["pass_pct"], 60)
        pair = result["comparison"]
        self.assertEqual(pair["delta_pp"], 20)
        self.assertEqual(pair["improved"], ["duplicate", "missing-id"])
        self.assertEqual(pair["regressed"], ["empty-id"])
        self.assertEqual(pair["all_pass"]["neither"], ["concurrent-create"])
        self.assertEqual(pair["observed_coverage"], {"baseline": 2, "either": 4})

    def test_repeats_require_every_attempt_for_coverage(self):
        result = score(sample("retrieval"))
        pair = result["comparison"]
        self.assertEqual(pair["delta_pp"], 25)
        self.assertEqual(pair["trials_per_case"], 2)
        self.assertEqual(pair["all_pass"]["baseline_only"], ["cancel"])
        self.assertEqual(pair["all_pass"]["candidate_only"], ["renew"])
        self.assertEqual(pair["check_regressions"][0]["check"], "latency_ms")

    def test_an_improved_check_can_mask_a_new_defect(self):
        data = sample()
        case = data["cases"][1]
        case["baseline"][0]["new_records"] = 0
        case["candidate"][0]["new_records"] = 1
        data["cases"] = [case]
        pair = score(data)["comparison"]
        self.assertEqual(pair["delta_pp"], 0)
        self.assertIsNone(pair["observed_coverage"])
        self.assertEqual(pair["check_regressions"][0]["check"], "new_records")

    def test_missing_evidence_does_not_erase_a_failure(self):
        result = score(sample("image"))
        self.assertIsNone(result["comparison"])
        arm = result["totals"]["baseline"]
        self.assertEqual(arm["fail"], 1)
        self.assertIsNone(arm["pass_pct"])
        self.assertEqual(arm["checks"], {"pass": 1, "fail": 1, "unknown": 1})

    def test_unknown_is_not_a_failure(self):
        data = sample()
        data["cases"][0]["baseline"][0]["status"] = None
        result = score(data)
        self.assertEqual(result["totals"]["baseline"]["unknown"], 1)
        self.assertIsNone(result["comparison"])
        self.assertIn("missing_evidence", result["blockers"])

    def test_unknown_in_failed_trial_also_blocks_difference(self):
        data = sample()
        data["cases"][1]["baseline"][0]["status"] = None
        result = score(data)
        self.assertIsNone(result["comparison"])
        self.assertEqual(result["totals"]["baseline"]["missing_checks"], 1)

    def test_different_models_give_separate_counts(self):
        result = score(sample("unmatched"))
        self.assertIsNone(result["comparison"])
        self.assertEqual(result["blockers"], ["different_model"])
        self.assertEqual(result["totals"]["candidate"]["pass"], 1)

    def test_unknown_or_inconsistent_controls_withhold_comparison(self):
        for key in ("budget", "environment", "model", "variant"):
            changed = "other" if key != "variant" else sample()["baseline"]["variant"]
            for value in (changed, None, "unknown"):
                with self.subTest(key=key, value=value):
                    data = sample()
                    data["candidate"][key] = value
                    result = score(data)
                    self.assertIsNone(result["comparison"])
                    self.assertTrue(result["blockers"])

    def test_unbalanced_trials_do_not_change_weight_silently(self):
        data = sample()
        trials = data["cases"][0]["baseline"]
        trials.append(trials[0])
        result = score(data)
        self.assertIsNone(result["comparison"])
        self.assertEqual(result["blockers"], ["unequal_trials"])

    def test_no_vendor_allowlist_and_multilingual_cases(self):
        data = sample()
        for arm in ("baseline", "candidate"):
            data[arm]["model"] = "社内モデル-17@r42"
        data["cases"][1]["id"] = "二重登録"
        self.assertIn("二重登録", score(data)["comparison"]["improved"])

    def test_boolean_does_not_match_one(self):
        data = sample()
        data["cases"][0]["baseline"][0]["records"] = True
        self.assertEqual(score(data)["totals"]["baseline"]["pass"], 1)

    def test_threshold_includes_boundary(self):
        data = sample("image")
        item = data["cases"][0]["baseline"][0]
        item.update(width_px=1024, label={"pass": True, "evidence": "transcribed"},
                    print={"pass": True, "evidence": "proof signed off"})
        self.assertEqual(score(data)["totals"]["baseline"]["pass"], 1)

    def test_outputs_do_not_echo_sensitive_observations(self):
        data = sample("image")
        data["cases"][0]["baseline"][0]["label"]["evidence"] = "private observation"
        for args in ([], ["--json"]):
            output = run(json.dumps(data), *args)
            self.assertEqual(output.returncode, 0)
            self.assertNotIn("private observation", output.stdout + output.stderr)

    def test_human_output_from_file_warns_on_exploratory_data(self):
        result = subprocess.run([sys.executable, "-I", str(CLI), str(ROOT / "examples/api.json")],
                                text=True, capture_output=True, timeout=10, check=True)
        self.assertIn("Exploratory", result.stdout)
        self.assertIn("empty-id", result.stdout)
        self.assertIn("+20 pp", result.stdout)


class InvalidInput(unittest.TestCase):
    def invalid(self, raw):
        result = run(raw, "--json")
        self.assertEqual(result.returncode, 2)
        self.assertFalse(result.stdout)
        self.assertNotIn("Traceback", result.stderr)

    def test_reject_broken_and_ambiguous_json(self):
        for raw in ("[", "null", '{"version":1,"version":2}', '{"n":NaN}'):
            self.invalid(raw)
        ambiguous = json.dumps(sample()).replace('"version": 1', '"version": 1, "version": 1')
        self.invalid(ambiguous)

    def test_reject_empty_sets_or_unmatched_keys(self):
        for value in ([], None, [{}], [{"status": 201}], [{"status": 201, "records": 1, "x": 0}]):
            data = sample()
            data["cases"][0]["baseline"] = value
            self.invalid(json.dumps(data))
        data = sample()
        data["cases"] = []
        self.invalid(json.dumps(data))

    def test_reject_duplicates_and_empty_or_control_character_ids(self):
        for name in ("duplicate", "", "line\nbreak", "\x1b[31m"):
            data = sample()
            data["cases"][0]["id"] = name
            self.invalid(json.dumps(data))

    def test_reject_unsupported_checks_even_if_value_missing(self):
        for spec in ({"shell": "date"}, {"min": True}, {"max": 1, "min": 0}, {"equals": None}):
            data = sample()
            data["cases"][0]["checks"]["status"] = spec
            data["cases"][0]["baseline"][0]["status"] = None
            self.invalid(json.dumps(data))

    def test_manual_review_requires_evidence(self):
        for item in (True, {"pass": True}, {"pass": True, "evidence": "  "},
                     {"pass": "yes", "evidence": "note"}):
            data = sample("image")
            data["cases"][0]["baseline"][0]["label"] = item
            self.invalid(json.dumps(data))

    def test_invalid_threshold_inputs(self):
        for value in ("100", False, [], 1e1000):
            data = sample("image")
            data["cases"][0]["baseline"][0]["width_px"] = value
            self.invalid(json.dumps(data))


if __name__ == "__main__":
    unittest.main()
