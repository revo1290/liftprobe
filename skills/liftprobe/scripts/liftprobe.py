#!/usr/bin/env python3
"""Summarize observable task results without calling a model. Python 3.10+."""
import argparse
import json
import math
from pathlib import Path
import sys
import unicodedata

FIXED = ("model", "environment", "budget")
ARMS = ("baseline", "candidate")


class Invalid(ValueError):
    """A data contract violation. Keep errors free of raw observations."""


def require(condition, message):
    if not condition:
        raise Invalid(message)


def fields(obj, expected, where):
    require(isinstance(obj, dict) and obj.keys() == set(expected),
            f"{where} requires exactly these fields: {', '.join(expected)}")


def label(value):
    return (isinstance(value, str) and value.strip() == value and bool(value)
            and all(unicodedata.category(c)[0] != "C" and c not in "\u2028\u2029"
                    for c in value))


def number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def validate_check(spec):
    require(isinstance(spec, dict) and len(spec) == 1, "Expected one check operator")
    op, expected = next(iter(spec.items()))
    if op == "equals":
        require(number(expected) or isinstance(expected, (str, bool)), "Invalid equals target")
    elif op in ("max", "min"):
        require(number(expected), "Expected a finite numeric threshold")
    elif op == "review":
        require(label(expected), "Review criterion missing or invalid")
    else:
        raise Invalid("Supported operators: equals, min, max, review")


def grade(spec, value):
    if value is None:
        return "unknown"
    op, expected = next(iter(spec.items()))
    if op == "review":
        fields(value, ("pass", "evidence"), "review")
        require(type(value["pass"]) is bool and isinstance(value["evidence"], str)
                and value["evidence"].strip(), "Review needs a boolean and evidence")
        passed = value["pass"]
    elif op == "equals":
        require(number(value) or isinstance(value, (str, bool)), "Expected a scalar")
        # In Python True == 1, which is not a match for a typed result.
        passed = value == expected and isinstance(value, bool) == isinstance(expected, bool)
    else:
        require(number(value), "Threshold observations must be finite numbers")
        passed = value >= expected if op == "min" else value <= expected
    return "pass" if passed else "fail"


def operator(spec):
    return {key: value for key, value in spec.items() if key != "requires"}


def grade_checks(checks, values):
    require(isinstance(values, dict) and values.keys() == checks.keys(),
            "Observations must match the checks. Use null for missing evidence")
    results = {name: grade(operator(spec), values[name]) for name, spec in checks.items()}
    blocked = {}
    for name, spec in checks.items():
        if "requires" in spec and results[spec["requires"]] != "pass":
            results[name] = "unknown"
            blocked[name] = spec["requires"]
    return results, blocked


def summarize_case(checks, trials):
    require(isinstance(trials, list) and trials, "Every arm needs at least one trial per case")
    counts = {"pass": 0, "fail": 0, "unknown": 0}
    issues = []
    passed_checks = dict.fromkeys(checks, 0)
    for index, trial in enumerate(trials, 1):
        results, blocked = grade_checks(checks, trial)
        for name, result in results.items():
            passed_checks[name] += int(result == "pass")
        failed = [name for name, result in results.items() if result == "fail"]
        missing = [name for name, result in results.items() if result == "unknown"]
        status = "fail" if failed else "unknown" if missing else "pass"
        counts[status] += 1
        if failed or missing:
            issues.append({"trial": index, "failed": failed, "missing": missing,
                           "blocked_by": blocked})
    return {**counts, "trials": len(trials), "issues": issues, "check_passes": passed_checks}


def summarize_arm(cases, arm):
    totals = {key: sum(case[arm][key] for case in cases)
              for key in ("pass", "fail", "unknown", "trials")}
    missing = sum(len(issue["missing"]) for case in cases for issue in case[arm]["issues"])
    rate = None if missing else round(100 * totals["pass"] / totals["trials"], 4)
    check_total = sum(case[arm]["trials"] * len(case[arm]["check_passes"]) for case in cases)
    passed = sum(sum(case[arm]["check_passes"].values()) for case in cases)
    return {**totals, "missing_checks": missing, "pass_pct": rate,
            "checks": {"pass": passed, "fail": check_total - passed - missing,
                       "unknown": missing}}


def blockers(data, cases, totals):
    reasons = []
    a, b = (data[name] for name in ARMS)

    def unknown(key, value):
        if value is None or value.casefold() in {"unknown", "?", "n/a", "latest", "不明", "未確認"}:
            return True
        return key == "model" and value.casefold().endswith(("-latest", ":latest", "@latest", "/latest"))

    for key in (*FIXED, "variant"):
        if any(unknown(key, value) for value in (a[key], b[key])):
            reasons.append(f"unknown_{key}")
        elif key in FIXED and a[key] != b[key]:
            reasons.append(f"different_{key}")
        elif key == "variant" and a[key] == b[key]:
            reasons.append("identical_variant")
    if len({case[arm]["trials"] for case in cases for arm in ARMS}) != 1:
        reasons.append("unequal_trials")
    if any(totals[arm]["missing_checks"] for arm in ARMS):
        reasons.append("missing_evidence")
    return reasons


def compare(cases, totals):
    improved, regressed, check_losses = [], [], []
    category = {(True, True): "both", (True, False): "baseline_only",
                (False, True): "candidate_only", (False, False): "neither"}
    groups = {key: [] for key in ("both", "baseline_only", "candidate_only", "neither")}
    repeats = cases[0]["baseline"]["trials"]
    for case in cases:
        a, b = (case[arm]["pass"] for arm in ARMS)
        if b > a:
            improved.append(case["id"])
        if a > b:
            regressed.append(case["id"])
        groups[category[a == repeats, b == repeats]].append(case["id"])
        for name, before in case["baseline"]["check_passes"].items():
            after = case["candidate"]["check_passes"][name]
            if after < before:
                check_losses.append({"case": case["id"], "check": name,
                                     "baseline": before, "candidate": after})
    union = len(cases) - len(groups["neither"])
    covered = union - len(groups["candidate_only"])
    delta = totals["candidate"]["pass"] - totals["baseline"]["pass"]
    return {
        "trials_per_case": repeats,
        "delta_pp": round(100 * delta / totals["baseline"]["trials"], 4),
        "improved": improved, "regressed": regressed,
        "all_pass": groups, "check_regressions": check_losses,
        "observed_coverage": {"baseline": covered, "either": union} if union else None,
    }


EVENTS = ("feedback", "new_input", "scope_change", "self_check", "access_change")
TRANSITIONS = {
    ("pass", "pass"): "preserved",
    ("fail", "pass"): "recovered",
    ("unknown", "pass"): "newly_verified",
    ("pass", "fail"): "regressed",
    ("fail", "fail"): "still_failing",
    ("unknown", "fail"): "newly_observed_failure",
    ("pass", "unknown"): "lost_evidence",
    ("fail", "unknown"): "lost_evidence",
    ("unknown", "unknown"): "still_unknown",
}


def checkpoint(checks, observations):
    status, blocked = grade_checks(checks, observations)
    counts = {key: list(status.values()).count(key) for key in ("pass", "fail", "unknown")}
    return {"checks": status, "counts": counts, "blocked_by": blocked}


def session(data):
    required = {"mode", "version", "checks", "first", "final"}
    require(required <= data.keys() <= required | {"added", "events"},
            "Expected version, mode, checks, first, final and optional events, added")
    checks = data["checks"]
    validate_checks(checks)
    events = data.get("events")
    if "events" in data:
        require(isinstance(events, list) and all(event in EVENTS for event in events),
                "Expected a list of supported session events")
    first = checkpoint(checks, data["first"])
    final = checkpoint(checks, data["final"])
    groups = {key: [] for key in dict.fromkeys(TRANSITIONS.values())}
    for name in checks:
        transition = first["checks"][name], final["checks"][name]
        groups[TRANSITIONS[transition]].append(name)
    added = data.get("added", {})
    require(isinstance(added, dict) and not checks.keys() & added.keys()
            and all(map(label, added)), "New requirements must have separate names")
    extra = {}
    for name, item in added.items():
        fields(item, ("check", "value"), "added requirement")
        validate_check(item["check"])
        extra[name] = grade(item["check"], item["value"])
    return {"version": 1, "mode": "session", "first": first, "final": final,
            "transitions": groups, "added": extra, "events": events,
            "comparison": None, "blockers": ["dependent_revisions"]}


def session_action(result):
    changes = result["transitions"]
    for group in ("regressed", "still_failing", "newly_observed_failure"):
        if changes[group]:
            return {"kind": "restore" if group == "regressed" else "repair",
                    "check": changes[group][0]}
    for status in ("fail", "unknown"):
        for key, value in result["added"].items():
            if value == status:
                return {"kind": "repair" if value == "fail" else "verify", "check": key}
    for group in ("lost_evidence", "still_unknown"):
        if changes[group]:
            return {"kind": "verify", "check": changes[group][0]}
    if changes["recovered"]:
        return {"kind": "prevent_rework", "check": changes["recovered"][0]}
    return {"kind": "preserve"}


def experiment_action(result):
    pair = result["comparison"]
    if pair:
        if pair["regressed"]:
            return {"kind": "restore", "case": pair["regressed"][0]}
        if pair["check_regressions"]:
            loss = pair["check_regressions"][0]
            return {"kind": "restore", "case": loss["case"], "check": loss["check"]}
    if result["blockers"] and result["blockers"] != ["missing_evidence"]:
        return {"kind": "match_controls"}
    arms = list(result["totals"])
    for arm in reversed(arms):
        for case in result["cases"]:
            for issue in case[arm]["issues"]:
                if issue["missing"]:
                    return {"kind": "verify", "arm": arm, "case": case["id"],
                            "check": issue["missing"][0], "trial": issue["trial"]}
    current = arms[-1]
    for case in result["cases"]:
        if case[current]["fail"]:
            kind = "repeat" if case[current]["pass"] else "repair"
            return {"kind": kind, "case": case["id"], "arm": current,
                    "check": case[current]["issues"][0]["failed"][0]}
    return {"kind": "holdout" if pair and pair["improved"] else "preserve"}


ACTIONS = {
    "restore": "Restore the lost behavior, then recheck the previously passing requirements.",
    "verify": "Obtain the missing observation on the requested input before grading.",
    "repair": "Reproduce the failing check and rerun it after one targeted change.",
    "prevent_rework": "Move this check before the first delivery and replay on an unseen input.",
    "match_controls": "Resolve the comparison blockers and rerun under matched conditions.",
    "repeat": "Repeat the variable case in fresh sessions before attributing a cause.",
    "preserve": "Keep the working setup. Use a harder unseen case if more evidence is needed.",
    "holdout": "Confirm the gain on held-out cases with the same budget and grading rules.",
}


def gate_status(result):
    if result.get("mode") == "session" or result["comparison"] is None:
        return 3
    pair = result["comparison"]
    return int(bool(pair["regressed"] or pair["check_regressions"]))


def render_session(result):
    lines = ["LiftProbe | Session review", "Dependent revisions. No A/B estimate."]
    for stage in ("first", "final"):
        values = result[stage]["counts"]
        lines.append(f'{stage}: {values["pass"]} passed, {values["fail"]} failed, '
                     f'{values["unknown"]} unknown')
        for name, required in result[stage]["blocked_by"].items():
            lines.append(f"  {name} unverified: requires {required}")
    for outcome, names in result["transitions"].items():
        if names:
            lines.append(f'{outcome.replace("_", " ")}: {", ".join(names)}')
    for check, state in result["added"].items():
        lines.append(f"Added scope: {check} ({state})")
    if result["events"] is not None:
        lines.append("Observed events: " + (", ".join(result["events"]) or "none"))
    return "\n".join(lines)


def report(result):
    body = render_session(result) if result.get("mode") == "session" else render(result)
    action = result["next_step"]
    target = ", ".join(f"{key}={value}" for key, value in action.items() if key != "kind")
    return body + "\nNext: " + ACTIONS[action["kind"]] + (f" [{target}]" if target else "")


def validate_checks(checks):
    require(isinstance(checks, dict) and checks and all(map(label, checks)),
            "Expected at least one named check per case")
    for spec in checks.values():
        require(isinstance(spec, dict), "Expected one check operator")
        if "requires" in spec:
            name = spec["requires"]
            require(label(name) and name in checks and isinstance(checks[name], dict)
                    and "requires" not in checks[name],
                    "Prerequisites must reference an independent check in the same case")
        validate_check(operator(spec))


def evaluate(data):
    require(isinstance(data, dict), "Expected a JSON object")
    require(type(data.get("version")) is int and data["version"] == 1, "Expected version 1")
    if data.get("mode") == "session":
        result = session(data)
        result["next_step"] = session_action(result)
        return result
    arms = ARMS if "candidate" in data else ("baseline",)
    fields(data, ("version", *arms, "cases"), "experiment")

    for arm in arms:
        fields(data[arm], (*FIXED, "variant"), arm)
        require(all(v is None or label(v) for v in data[arm].values()),
                "Metadata must be nonempty labels or null")
    require(isinstance(data["cases"], list) and data["cases"], "Expected at least one case")
    seen, cases = set(), []
    for item in data["cases"]:
        fields(item, ("id", "checks", *arms), "case")
        key, checks = item["id"], item["checks"]
        require(label(key) and key not in seen, "Missing, duplicate or invalid case ID")
        seen.add(key)
        validate_checks(checks)
        case = {"id": key}
        for arm in arms:
            case[arm] = summarize_case(checks, item[arm])
        cases.append(case)
    totals = {arm: summarize_arm(cases, arm) for arm in arms}
    reasons = blockers(data, cases, totals) if len(arms) == 2 else []
    pair = compare(cases, totals) if len(arms) == 2 and not reasons else None
    result = {"version": 1, "totals": totals, "comparison": pair,
              "blockers": reasons, "cases": cases}
    result["next_step"] = experiment_action(result)
    return result


def render(result):
    lines = ["LiftProbe | Observed task results"]
    for arm, v in result["totals"].items():
        rate = "rate withheld" if v["pass_pct"] is None else f'{v["pass_pct"]:g}%'
        lines.append(f'{arm}: {v["pass"]}/{v["trials"]} passed ({rate}), '
                     f'{v["fail"]} failed, {v["unknown"]} unresolved, '
                     f'{v["missing_checks"]} missing checks')
        checks = v["checks"]
        lines.append(f'  Checks: {checks["pass"]} passed, {checks["fail"]} failed, '
                     f'{checks["unknown"]} unknown')
    pair = result["comparison"]
    if pair:
        n = pair["trials_per_case"]
        lines.append(f'Difference: {pair["delta_pp"]:+g} pp | {n} trial(s) per case per arm')
        if n == 1:
            lines.append("Exploratory: one attempt per case.")
        for desc, key in (("More passes", "improved"), ("Fewer passes", "regressed")):
            lines.append(desc + ": " + (", ".join(pair[key]) or "none"))
        for loss in pair["check_regressions"]:
            lines.append(f'Check regression: {loss["case"]} / {loss["check"]} '
                         f'({loss["baseline"]} -> {loss["candidate"]} passes)')
        cov = pair["observed_coverage"]
        fraction = f'{cov["baseline"]}/{cov["either"]}' if cov else "undefined"
        neither = len(pair["all_pass"]["neither"])
        lines.append(f"Cases passing every trial: baseline / either = {fraction}, neither = {neither}")
        lines.append("Coverage describes these cases only. Model capacity is unknown.")
    elif result["blockers"]:
        lines.append("Comparison withheld: " + ", ".join(result["blockers"]))
    else:
        lines.append("Single condition. No improvement estimate.")
    for item in result["cases"]:
        for arm in result["totals"]:
            for issue in item[arm]["issues"]:
                for name, required in issue["blocked_by"].items():
                    lines.append(f'  {item["id"]} / {arm} #{issue["trial"]} '
                                 f'{name} unverified: requires {required}')
                for status in ("failed", "missing"):
                    if issue[status]:
                        lines.append(f'  {item["id"]} / {arm} #{issue["trial"]} '
                                     f'{status}: {", ".join(issue[status])}')
    return "\n".join(lines)


def unique(items):
    result = {}
    for key, value in items:
        require(key not in result, "Duplicate JSON key")
        result[key] = value
    return result


def reject_constant(_):
    raise Invalid("Non-finite JSON number")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", help="UTF-8 experiment JSON or - for stdin")
    parser.add_argument("--json", action="store_true", help="Output structured results")
    parser.add_argument("--gate", action="store_true",
                        help="Exit 1 on observed regression or 3 if no valid A/B result")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read() if args.input == "-" else Path(args.input).read_bytes()
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                          parse_constant=reject_constant)
        result = evaluate(data)
    except Invalid as exc:
        parser.error(str(exc))
    except json.JSONDecodeError as exc:
        parser.error(f"Invalid JSON at line {exc.lineno}, column {exc.colno}")
    except (OSError, RecursionError, ValueError):
        parser.error("Cannot read experiment as UTF-8 JSON")
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else report(result))
    return gate_status(result) if args.gate else 0


if __name__ == "__main__":
    sys.exit(main())
