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
        env={**os.environ, "LC_ALL": "C.UTF-8"},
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
        self.assertEqual(pair["observed_coverage"], {"baseline": 2, "candidate": 3, "either": 4})
        self.assertIn("A 50% -> B 75% (counts 4 of 5 case(s)", run(json.dumps(sample()), "--lang", "en").stdout)

    def test_observed_reach_shows_what_it_leaves_out(self):
        def reach_line(passes):
            data = sample()
            data["checks"] = {"ok": True}
            data["cases"] = [{"id": f"c{i}", "baseline": [{"ok": ok}], "candidate": [{"ok": ok}]}
                             for i, ok in enumerate(passes)]
            text = run(json.dumps(data), "--lang", "en").stdout
            return [line for line in text.splitlines() if "observed reach" in line]

        self.assertIn("counts 1 of 10 case(s)", reach_line([True] + [False] * 9)[0])
        self.assertEqual(reach_line([False, False]), [])  # Nothing passed: there is no base.

    def test_repeats_require_every_attempt_for_coverage(self):
        result = score(sample("retrieval"))
        pair = result["comparison"]
        self.assertEqual(pair["delta_pp"], 25)
        self.assertEqual(pair["trials_per_case"], 2)
        self.assertEqual(pair["all_pass"]["baseline_only"], ["cancel"])
        self.assertEqual(pair["all_pass"]["candidate_only"], ["renew"])
        self.assertEqual(pair["losses"][0]["checks"],
                         [{"check": "latency_ms", "baseline": 2, "candidate": 1}])

    def test_an_improved_check_can_mask_a_new_defect(self):
        data = sample()
        case = data["cases"][1]
        case["baseline"][0]["new_records"] = 0
        case["candidate"][0]["new_records"] = 1
        data["cases"] = [case]
        pair = score(data)["comparison"]
        self.assertEqual(pair["delta_pp"], 0)
        self.assertIsNone(pair["observed_coverage"])
        self.assertNotIn("observed reach", run(json.dumps(data), "--lang", "en").stdout)
        self.assertEqual(pair["losses"][0]["checks"][0]["check"], "new_records")

    def test_missing_evidence_does_not_erase_a_failure(self):
        result = score(sample("image"))
        self.assertIsNone(result["comparison"])
        self.assertNotIn("observed reach", run(json.dumps(sample("image")), "--lang", "en").stdout)
        arm = result["totals"]["baseline"]
        self.assertEqual(arm["fail"], 1)
        self.assertEqual(arm["pass_pct"], 0)
        self.assertEqual(arm["checks"], {"pass": 1, "fail": 1, "unknown": 1})
        self.assertEqual(result["next_step"]["check"], "label")

    def test_unknown_is_not_a_failure(self):
        data = sample()
        data["cases"][0]["baseline"][0]["status"] = None
        result = score(data)
        arm = result["totals"]["baseline"]
        self.assertEqual((arm["unknown"], arm["pass_pct"], arm["pass_pct_range"]), (1, None, [20, 40]))
        pair = result["comparison"]
        self.assertIsNone(pair["delta_pp"])
        self.assertEqual(pair["delta_pp_range"], [20, 40])
        self.assertEqual(pair["undecided"], ["create"])
        self.assertIsNone(pair["observed_coverage"])

    def test_omitted_observation_is_unknown(self):
        data = sample()
        explicit = sample()
        del data["cases"][0]["baseline"][0]["status"]
        explicit["cases"][0]["baseline"][0]["status"] = None
        self.assertEqual(score(data), score(explicit))

    def test_a_failed_trial_stays_settled_when_another_check_is_missing(self):
        data = sample()
        data["cases"] = data["cases"][1:3]
        data["cases"][0]["baseline"][0]["status"] = None
        pair = score(data)["comparison"]
        self.assertEqual(pair["delta_pp"], 100)
        # A check-level loss could still hide behind the gap.
        self.assertEqual(pair["verdict"], "incomplete")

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
        result = subprocess.run([sys.executable, "-I", str(CLI), str(ROOT / "examples/api.json"),
                                 "--lang", "en"], text=True, capture_output=True, timeout=10, check=True)
        self.assertIn("could be chance", result.stdout)
        self.assertIn("empty-id", result.stdout)
        self.assertIn("+20 points", result.stdout)

    def test_rounding_and_tolerance(self):
        for check, value, expected in (
                ({"equals": 0.3}, 0.1 + 0.2, "pass"), ({"max": 0.3}, 0.1 + 0.2, "pass"),
                ({"equals": 0.3}, 0.3001, "fail"), ({"equals": 10**17}, 10**17 + 1, "fail"),
                ({"equals": 100, "tolerance": 2}, 102, "pass"),
                ({"equals": 100, "tolerance": 2}, 102.1, "fail"),
                ({"equals": 0.3, "tolerance": 0.01}, 0.31, "pass"),
                ({"equals": 0.3, "tolerance": 0.01}, 0.3101, "fail"),
                ({"equals": 1700000000}, 1700000001.0, "fail"),
                ({"max": 1000000000}, 1000000000.9, "fail"),
                ({"min": 1, "max": 5}, 5, "pass"), ({"min": 1, "max": 5}, 6, "fail"),
                (201, 201, "pass"), ("ok", "OK", "fail")):
            with self.subTest(check=check, value=value):
                data = {"baseline": {}, "checks": {"x": check},
                        "cases": [{"id": "a", "baseline": [{"x": value}]}]}
                self.assertEqual(score(data)["totals"]["baseline"][expected], 1)

    def test_type_mismatch_is_flagged_without_its_value(self):
        data = sample()
        data["cases"][0]["baseline"][0]["status"] = "201"
        self.assertEqual(len(score(data)["warnings"]), 1)
        output = run(json.dumps(data)).stdout
        self.assertIn("cases[1] create > baseline #1 > status", output)
        self.assertNotIn('"201"', output)

    def test_shared_setup_and_checks_equal_the_long_form(self):
        data = sample("retrieval")
        short = {"setup": {k: v for k, v in data["baseline"].items() if k != "variant"},
                 "checks": data["cases"][0]["checks"],
                 "baseline": {"variant": data["baseline"]["variant"]},
                 "candidate": {"variant": data["candidate"]["variant"]},
                 "cases": [{k: v for k, v in case.items() if k != "checks"} for case in data["cases"]]}
        self.assertEqual(score(short), score(data))


def repeated(before, after, trials, cases=1):
    """Build an A/B file with the given number of passes per case."""
    return {"setup": {"model": "m@1", "environment": "e", "budget": "b"},
            "baseline": {"variant": "a"}, "candidate": {"variant": "b"},
            "checks": {"ok": True},
            "cases": [{"id": f"c{i}", "baseline": [{"ok": n < before} for n in range(trials)],
                       "candidate": [{"ok": n < after} for n in range(trials)]}
                      for i in range(cases)]}


class Verdicts(unittest.TestCase):
    def test_verdicts(self):
        for args, verdict, p in (
                ((10, 9, 10), "possible_regression", 1), ((3, 0, 3), "regressed", 0.1),
                ((1, 0, 1), "possible_regression", 1), ((5, 6, 10), "promising", 1),
                ((0, 1, 1, 6), "improved", 0.0312), ((0, 1, 1, 5), "promising", 0.0625),
                ((2, 2, 3), "no_difference", 1), ((8, 6, 10, 12), "regressed", 0.0015)):
            with self.subTest(args=args):
                pair = score(repeated(*args))["comparison"]
                self.assertEqual(pair["verdict"], verdict)
                self.assertAlmostEqual(pair["p_value"], p, places=3)

    def test_a_check_blocked_by_a_failure_is_not_missing_evidence(self):
        data = repeated(0, 4, 4)
        data["checks"]["ms"] = {"max": 500, "requires": "ok"}
        for arm in ("baseline", "candidate"):
            for trial in data["cases"][0][arm]:
                trial["ms"] = 400
        self.assertEqual(score(data)["comparison"]["verdict"], "improved")
        data["cases"][0]["candidate"][0]["ms"] = None
        result = score(data)
        self.assertEqual(result["comparison"]["verdict"], "incomplete")
        self.assertEqual(result["next_step"]["check"], "ms")

    def test_suggested_repeat_count_settles_the_same_rates(self):
        for before, after, trials in ((1, 0, 1), (10, 9, 10), (2, 1, 2)):
            step = score(repeated(before, after, trials))["next_step"]
            self.assertEqual(step["kind"], "confirm_loss")
            factor = step["trials"] // trials
            again = repeated(before * factor, after * factor, step["trials"])
            self.assertEqual(score(again)["comparison"]["verdict"], "regressed")

    def test_worst_loss_and_most_frequent_failure_come_first(self):
        data = repeated(3, 2, 3, cases=2)
        data["cases"][1]["candidate"] = [{"ok": False}] * 3
        # Neither case settles it alone once two are tested. Together they do.
        self.assertEqual(score(data)["next_step"],
                         {"kind": "restore", "check": "ok", "cases": ["c0", "c1"]})
        self.assertEqual(score(data)["comparison"]["losses"][0]["case"], "c1")
        single = repeated(2, 2, 3, cases=2)
        del single["candidate"]
        for case in single["cases"]:
            del case["candidate"]
        self.assertEqual(score(single)["next_step"]["kind"], "stabilize")
        single["cases"][1]["baseline"] = [{"ok": False}] * 3
        step = score(single)["next_step"]
        self.assertEqual((step["kind"], step["case"]), ("repair", "c1"))


class ManyCases(unittest.TestCase):
    def noise(self, cases):
        """Twenty flaky cases. One of them flips completely by luck."""
        data = repeated(2, 2, 3, cases=cases)
        data["cases"][0]["baseline"] = [{"ok": True}] * 3
        data["cases"][0]["candidate"] = [{"ok": False}] * 3
        data["cases"][1]["baseline"] = [{"ok": False}] * 3
        data["cases"][1]["candidate"] = [{"ok": True}] * 3
        return data

    def test_one_lucky_flip_among_many_cases_is_not_a_clear_loss(self):
        pair = score(self.noise(20))["comparison"]
        self.assertEqual(pair["verdict"], "possible_regression")
        self.assertEqual(pair["losses"][0]["p_value"], 0.05)
        self.assertFalse(pair["losses"][0]["clear"])
        self.assertLess(pair["loss_threshold"], 0.05)

    def test_a_large_flip_survives_the_correction(self):
        data = self.noise(20)
        data["cases"][0]["baseline"] = [{"ok": True}] * 8
        data["cases"][0]["candidate"] = [{"ok": False}] * 8
        self.assertEqual(score(data)["comparison"]["verdict"], "regressed")

    def test_cases_may_have_different_trial_counts(self):
        data = repeated(3, 3, 3, cases=2)
        data["cases"][1] = {"id": "again", "baseline": [{"ok": True}] * 8,
                            "candidate": [{"ok": False}] * 8}
        pair = score(data)["comparison"]
        self.assertEqual((pair["verdict"], pair["trials_per_case"]), ("regressed", None))
        data["cases"][1]["candidate"].pop()
        result = score(data)
        self.assertEqual(result["blockers"], ["unequal_trials"])
        self.assertEqual(result["next_step"], {"kind": "equalize", "cases": ["again"]})

    def test_a_small_drop_in_every_case_adds_up(self):
        pair = score(repeated(3, 2, 3, cases=8))["comparison"]
        self.assertFalse(any(loss["clear"] for loss in pair["losses"]))
        self.assertEqual(pair["check_losses"][0]["check"], "ok")
        self.assertEqual(len(pair["check_losses"][0]["cases"]), 8)


class NextRun(unittest.TestCase):
    def test_blank_file_says_what_to_fill_in(self):
        made = subprocess.run([sys.executable, "-I", str(CLI), "--init", "ab"], capture_output=True,
                              text=True, encoding="utf-8", timeout=10).stdout
        step = score(json.loads(made))["next_step"]
        self.assertEqual(step["fields"], ["model", "environment", "budget", "variant", "results"])
        text = run(made, "--lang", "ja").stdout
        self.assertIn("記入して", text)
        self.assertNotIn("0-3", text)

    def test_mismatched_setup_names_the_field(self):
        step = score(sample("unmatched"))["next_step"]
        self.assertEqual(step, {"kind": "match_controls", "fields": ["model"]})

    def test_rerun_keeps_the_prerequisite_of_a_lost_check(self):
        data = repeated(3, 3, 3)
        data["checks"] = {"rows": True, "ms": {"max": 5, "requires": "rows"}, "other": True}
        for arm, ms in (("baseline", 1), ("candidate", 9)):
            data["cases"][0][arm] = [{"rows": True, "ms": ms, "other": True}]
        again = json.loads(run(json.dumps(data), "--rerun").stdout)
        case = again["cases"][0]
        self.assertEqual(list(case["checks"]), ["rows", "ms"])
        self.assertEqual(case["candidate"], [{"rows": None, "ms": None}] * 3)
        self.assertEqual(again["setup"], data["setup"])

    def test_rerun_of_a_promising_change_keeps_every_case(self):
        data = repeated(1, 2, 3, cases=2)
        again = json.loads(run(json.dumps(data), "--rerun").stdout)
        needed = score(data)["next_step"]["trials"]
        self.assertEqual([len(case["candidate"]) for case in again["cases"]], [needed, needed])
        self.assertEqual(again["checks"], {"ok": True})

    def test_rerun_rejects_a_session(self):
        output = run(json.dumps(sample("session")), "--rerun")
        self.assertEqual(output.returncode, 2)
        self.assertNotIn("Traceback", output.stderr)


class Template(unittest.TestCase):
    def init(self, *args):
        return subprocess.run([sys.executable, "-I", str(CLI), *args], capture_output=True,
                              text=True, encoding="utf-8", timeout=10)

    def test_templates_are_valid_and_claim_nothing(self):
        for kind in ("single", "ab", "session"):
            output = self.init("--init", kind, "--check", "status=201", "--check", "ms<=500",
                               "--check", "tone~Polite", "--lang", "ja")
            self.assertEqual(output.returncode, 0, output.stderr)
            data = json.loads(output.stdout)
            self.assertEqual(data["checks"], {"status": {"equals": 201}, "ms": {"max": 500},
                                              "tone": {"review": "Polite"}})
            result = run(output.stdout, "--gate")
            self.assertEqual(result.returncode, 3)

    def test_template_cases_and_trials(self):
        output = self.init("--init", "ab", "--case", "x", "--case", "y", "--trials", "2")
        cases = json.loads(output.stdout)["cases"]
        self.assertEqual([case["id"] for case in cases], ["x", "y"])
        self.assertEqual(len(cases[0]["candidate"]), 2)

    def test_two_bounds_on_one_name_are_merged_and_repeats_rejected(self):
        output = self.init("--init", "ab", "--check", "w>=1", "--check", "w<=5")
        self.assertEqual(json.loads(output.stdout)["checks"], {"w": {"min": 1, "max": 5}})
        for extra in ("w>=2", "w=3"):
            output = self.init("--init", "ab", "--check", "w>=1", "--check", extra)
            self.assertEqual(output.returncode, 2)
            self.assertIn("w", output.stderr)

    def test_redirected_template_is_utf8_on_any_locale(self):
        for name in ("二重登録", "café"):
            made = subprocess.run([sys.executable, str(CLI), "--init", "ab", "--case", name],
                                  capture_output=True, timeout=10,
                                  env={**os.environ, "PYTHONIOENCODING": "cp932"})
            self.assertEqual(json.loads(made.stdout.decode("utf-8"))["cases"][0]["id"], name)

    def test_mistyped_operators_are_rejected(self):
        for rule in ("status==201", "ms=<500", "ms<==5", "status!=201", "a=>1"):
            output = self.init("--init", "ab", "--check", rule)
            self.assertEqual(output.returncode, 2, rule)
        output = self.init("--init", "ab", "--check", 'tag="<b>"', "--check", "note~a=b")
        self.assertEqual(json.loads(output.stdout)["checks"],
                         {"tag": {"equals": "<b>"}, "note": {"review": "a=b"}})

    def test_bad_options(self):
        for args in ([], ["--init", "ab", "file.json"], ["--init", "ab", "--check", "status"],
                     ["--init", "ab", "--check", "ms<=fast"], ["--init", "ab", "--trials", "0"],
                     ["--init", "session", "--trials", "2"], ["x.json", "--case", "a"], ["missing.json"]):
            output = self.init(*args)
            self.assertEqual(output.returncode, 2, args)
            self.assertNotIn("Traceback", output.stderr)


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
        for value in ([], None, [None], [{"status": 201, "records": 1, "x": 0}]):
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
        for spec in ({"shell": "date"}, {"min": True}, {"max": 0, "min": 1}, {"equals": None},
                     {"equals": 1, "max": 2}, {"equals": "a", "tolerance": 1}, {}, None, []):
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
        for value in ("100", False, [], 1e1000, 10**400):
            data = sample("image")
            data["cases"][0]["baseline"][0]["width_px"] = value
            self.invalid(json.dumps(data))

    def test_errors_name_the_place_and_the_fix(self):
        data = sample()
        data["cases"][3]["checks"]["status"] = {"equal": 400}
        data["cases"][0]["candidate"][0]["recods"] = "private value"
        error = run(json.dumps(data)).stderr
        self.assertIn("cases[4] empty-id > checks > status: unknown field: equal (did you mean equals?)", error)
        self.assertIn("cases[1] create > candidate #1: unknown field: recods", error)
        self.assertNotIn("private value", error)
        self.assertIn("equals の間違い？", run(json.dumps(data), "--lang", "ja").stderr)

    def test_windows_encodings(self):
        raw = json.dumps(sample("session"))
        for encoding in ("utf-8-sig", "utf-16"):
            result = subprocess.run([sys.executable, "-I", str(CLI), "-"], input=raw.encode(encoding),
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
