"""User-visible behavior for single conversations and controlled reruns."""
import itertools
import json
import unittest

from test_cli import run, sample, score


class SessionReview(unittest.TestCase):
    def test_equal_total_counts_can_hide_rework(self):
        result = score(sample("session"))
        self.assertEqual(result["first"]["counts"], result["final"]["counts"])
        self.assertEqual(result["transitions"]["recovered"], ["integer_amount"])
        self.assertEqual(result["transitions"]["regressed"], ["data_rows"])
        self.assertEqual(result["transitions"]["preserved"], ["header"])
        self.assertEqual(result["added"], {"bom": "pass"})
        self.assertEqual(result["next_step"], {"kind": "restore", "check": "data_rows"})
        self.assertIsNone(result["comparison"])
        self.assertNotIn("delta_pp", result)

    def test_every_transition_with_missing_evidence(self):
        names = ("pass", "fail", "unknown")
        values = (True, False, None)
        pairs = list(itertools.product(range(3), repeat=2))
        labels = [f"{names[x]}-{names[y]}" for x, y in pairs]
        data = {"mode": "session", "version": 1,
                "checks": {key: {"equals": True} for key in labels},
                "first": {key: values[x] for key, (x, _) in zip(labels, pairs)},
                "final": {key: values[y] for key, (_, y) in zip(labels, pairs)}}
        result = score(data)
        groups = result["transitions"]
        self.assertEqual(groups["recovered"], ["fail-pass"])
        self.assertEqual(groups["regressed"], ["pass-fail"])
        self.assertEqual(groups["newly_verified"], ["unknown-pass"])
        self.assertEqual(groups["newly_observed_failure"], ["unknown-fail"])
        self.assertEqual(groups["lost_evidence"], ["pass-unknown"])
        self.assertEqual(groups["unconfirmed_fix"], ["fail-unknown"])
        self.assertCountEqual(sum(groups.values(), []), labels)
        self.assertIsNone(result["events"])

    def test_scope_does_not_rewrite_the_original_grade(self):
        data = sample("session")
        data["added"]["bom"]["value"] = False
        result = score(data)
        self.assertEqual(result["added"]["bom"], "fail")
        self.assertEqual(result["final"]["counts"], {"pass": 2, "fail": 1, "unknown": 1})
        self.assertEqual(result["events"], ["feedback", "scope_change"])

    def test_performance_on_the_wrong_workload_is_unknown(self):
        data = sample("session")
        result = score(data)
        self.assertEqual(result["final"]["checks"]["time_ms_at_10_rows"], "unknown")
        self.assertEqual(result["final"]["blocked_by"], {"time_ms_at_10_rows": "data_rows"})
        data["final"]["data_rows"] = 10
        result = score(data)
        self.assertEqual(result["final"]["checks"]["time_ms_at_10_rows"], "pass")
        self.assertEqual(result["transitions"]["newly_verified"], ["time_ms_at_10_rows"])
        self.assertEqual(result["next_step"]["kind"], "prevent_rework")

    def test_prerequisite_order_does_not_matter(self):
        data = sample("session")
        data["checks"] = dict(reversed(data["checks"].items()))
        data["final"]["data_rows"] = None
        result = score(data)
        self.assertEqual(result["final"]["checks"]["time_ms_at_10_rows"], "unknown")
        # The row count has to be known before the timing means anything.
        self.assertEqual(result["next_step"], {"kind": "verify", "check": "data_rows"})

    def test_original_gaps_come_before_later_scope(self):
        data = {"mode": "session", "checks": {"a": True, "b": True},
                "first": {"a": True, "b": False}, "final": {},
                "added": {"later": {"check": True}}}
        self.assertEqual(score(data)["next_step"], {"kind": "verify", "check": "b"})

    def test_no_reviewer_evidence_or_observations_in_output(self):
        data = sample("session")
        data["added"]["bom"] = {"check": {"review": "private question"},
                                "value": {"pass": True, "evidence": "private text"}}
        data["first"]["header"] = "private input"
        for args in [[], ["--json"]]:
            result = run(json.dumps(data), *args)
            self.assertEqual(result.returncode, 0)
            self.assertNotIn("private", result.stdout + result.stderr)

    def test_human_summary_distinguishes_scope_and_data_loss(self):
        result = run(json.dumps(sample("session")))
        self.assertRegex(result.stdout, r"data_rows +worse")
        self.assertIn("needs data_rows", result.stdout)
        self.assertIn("Added later: bom", result.stdout)
        self.assertNotIn("B - A", result.stdout)

    def test_reject_malformed_or_overlapping_scope(self):
        for update in ({"final": {"x": 1}}, {"final": None}, {"events": ["secret"]}, {"events": None},
                       {"added": {"header": {}}}, {"added": {"bom": {"value": 1}}},
                       {"checks": {}}, {"mode": "unknown"}, {"version": True}):
            data = sample("session")
            data.update(update)
            result = run(json.dumps(data))
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)

    def test_bad_event_lists_the_allowed_values(self):
        data = sample("session")
        data["events"] = ["user_feedback"]
        self.assertIn("scope_change", run(json.dumps(data)).stderr)

    def test_bad_prerequisites_are_not_silently_skipped(self):
        for name in ("deleted", "data_rows", "time_ms_at_10_rows", None, ["data_rows"]):
            data = sample("session")
            data["checks"]["data_rows"]["requires"] = name
            result = run(json.dumps(data))
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("Traceback", result.stderr)


class RegressionGate(unittest.TestCase):
    def gate(self, data, expected):
        result = run(json.dumps(data), "--gate", "--json")
        self.assertEqual(result.returncode, expected, result.stderr)
        return json.loads(result.stdout)

    def test_net_gain_with_a_lost_case_does_not_pass(self):
        data = sample()
        result = self.gate(data, 4)
        self.assertGreater(result["comparison"]["delta_pp"], 0)
        self.assertEqual(result["next_step"], {"kind": "confirm_loss", "case": "empty-id",
                                               "check": "status", "trials": 3})
        # The suggested run repeats only what got worse.
        again = json.loads(run(json.dumps(data), "--rerun").stdout)
        self.assertEqual([case["id"] for case in again["cases"]], ["empty-id"])
        again["cases"][0].update(baseline=[{"status": 400}] * 3, candidate=[{"status": 201}] * 3)
        self.assertEqual(self.gate(again, 1)["next_step"]["kind"], "restore")

    def test_check_loss_inside_a_failed_case_also_fails(self):
        data = sample()
        duplicate = data["cases"][1]
        data["cases"] = [duplicate]
        duplicate["baseline"][0]["new_records"] = 0
        duplicate["candidate"][0]["new_records"] = 1
        result = self.gate(data, 4)
        self.assertEqual(result["next_step"]["check"], "new_records")

    def test_gate_checks_regressions_not_absolute_pass_rates(self):
        data = sample()
        for case in data["cases"]:
            case["candidate"] = case["baseline"]
        result = self.gate(data, 0)
        self.assertEqual(result["next_step"]["kind"], "repair")
        self.assertEqual(result["comparison"]["delta_pp"], 0)

    def test_complete_clean_improvement_suggests_unseen_cases(self):
        data = sample()
        data["cases"] = data["cases"][:3]
        self.assertEqual(self.gate(data, 0)["next_step"], {"kind": "confirm_gain", "trials": 3})
        for case in data["cases"]:
            for arm in ("baseline", "candidate"):
                case[arm] *= 3
        self.assertEqual(self.gate(data, 0)["next_step"]["kind"], "holdout")

    def test_insufficient_experiments_do_not_pass(self):
        for name in ("session", "image", "unmatched"):
            result = self.gate(sample(name), 3)
            self.assertIsNone(result["comparison"])

    def test_floating_model_labels_do_not_pass(self):
        for version in ("engine:latest", "test-LATEST", "不明", "test@latest", "test/latest"):
            data = sample()
            for arm in ("baseline", "candidate"):
                data[arm]["model"] = version
            result = self.gate(data, 3)
            self.assertIn("unknown_model", result["blockers"])

    def test_missing_evidence_never_passes_but_cannot_hide_a_loss(self):
        data = sample()
        data["cases"] = data["cases"][:3]
        data["cases"][0]["candidate"][0]["status"] = None
        self.assertEqual(self.gate(data, 3)["next_step"]["check"], "status")
        data = sample()
        data["cases"][0]["candidate"][0]["status"] = None
        self.assertEqual(self.gate(data, 4)["comparison"]["losses"][0]["case"], "empty-id")

    def test_invalid_json_remains_distinct(self):
        self.assertEqual(run("{", "--gate").returncode, 2)


if __name__ == "__main__":
    unittest.main()
