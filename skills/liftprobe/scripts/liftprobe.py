#!/usr/bin/env python3
"""Score recorded task results offline. Python 3.10+, standard library only."""
import argparse
import bisect
import codecs
import difflib
import json
import math
import os
from pathlib import Path
import re
import sys
import unicodedata

FIXED = ("model", "environment", "budget")
ARMS = ("baseline", "candidate")
EVENTS = ("feedback", "new_input", "scope_change", "self_check", "access_change")
ALPHA = 0.05
MAX_TRIALS = 100  # Stop estimating the required sample size here.
MAX_ERRORS = 10

# Every user-facing string, as (English, Japanese).
TEXT = {
    # Input errors
    "no_file": ("Cannot read the file: {name}", "ファイルを読めません: {name}"),
    "encoding": ("The input is not UTF-8 text", "入力がUTF-8のテキストではありません"),
    "json": ("Invalid JSON at line {line}, column {col}: {why}",
             "JSONの書式エラー（{line}行 {col}列）: {why}"),
    "json_depth": ("The JSON is too large or nested too deeply", "JSONの数値が大きすぎるか、入れ子が深すぎます"),
    "duplicate_key": ("Duplicate key: {name}", "キーが重複しています: {name}"),
    "non_finite": ("NaN and Infinity are not allowed", "NaNやInfinityは使えません"),
    "object": ("must be an object {{...}}", "オブジェクト {{...}} にしてください"),
    "version": ("version must be 1", "versionは1にしてください"),
    "mode": ('mode must be "session" or omitted', "modeは\"session\"にするか、省略してください"),
    "missing_field": ("missing field: {name}", "必須の項目がありません: {name}"),
    "unknown_field": ("unknown field: {name}{hint}", "知らない項目です: {name}{hint}"),
    "hint": (" (did you mean {name}?)", "（{name} の間違い？）"),
    "label": ("must be nonempty text without surrounding spaces or control characters",
              "空でない文字列にしてください（前後の空白と制御文字は不可）"),
    "label_or_null": ("must be nonempty text, or null if unknown",
                      "空でない文字列にしてください。不明ならnull"),
    "no_checks": ("needs at least one check", "合格条件が1つ以上必要です"),
    "operator": ("use equals, min, max or review", "equals、min、max、reviewのどれかを使ってください"),
    "operator_mix": ("only min and max can be combined", "組み合わせられるのはminとmaxだけです"),
    "equals": ("equals takes text, true/false or a number", "equalsには文字列、true/false、数値を指定してください"),
    "number": ("must be a number", "数値にしてください"),
    "range": ("min is greater than max", "minがmaxより大きくなっています"),
    "tolerance": ("tolerance needs a numeric equals and a value of 0 or more",
                  "toleranceは数値のequalsと一緒に、0以上で指定してください"),
    "requires": ("requires must name another check that has no requires of its own",
                 "requiresには、自身がrequiresを持たない別の条件名を指定してください"),
    "no_cases": ("needs at least one case", "ケースが1つ以上必要です"),
    "duplicate_id": ("duplicate case id", "ケースのidが重複しています"),
    "no_trials": ("needs a list with at least one trial", "1回以上の試行をリストで入れてください"),
    "scalar": ("must be text, true/false, a number, or null if unknown",
               "文字列、true/false、数値のどれかにしてください。不明ならnull"),
    "number_or_null": ("must be a number, or null if unknown", "数値にしてください。不明ならnull"),
    "review": ('must be {{"pass": true or false, "evidence": "..."}}, or null if unknown',
               "{{\"pass\": trueかfalse, \"evidence\": \"根拠\"}} の形にしてください。不明ならnull"),
    "events": ("must be a list of: {names}", "次の値のリストにしてください: {names}"),
    "added_name": ("already used in checks. Give the later requirement another name",
                   "checksと同じ名前です。後から増えた条件には別の名前を付けてください"),
    "more_errors": ("... and {n} more", "ほか{n}件"),
    "type_warning": ("{where}: expected {want}, got {got}. Fix the input if only the format differs.",
                     "{where}: 条件は{want}、観測値は{got}です。表記の違いだけなら入力を直してください。"),
    "text": ("text", "文字列"), "bool": ("true/false", "true/false"), "num": ("a number", "数値"),
    # Report
    "warning": ("Warning: ", "注意: "),
    "next": ("Next: ", "次の一手: "),
    "h_single": ("Result: {passed} of {trials} trials passed{open}",
                 "結果: {trials}回中{passed}回合格{open}"),
    "open": (", {n} undecided", "、判定保留{n}回"),
    "h_blocked": ("Result: no comparison. {reasons}", "判定: 比較できません。{reasons}"),
    "v_regressed": ("Verdict: do not adopt B as it is. Chance alone is unlikely to explain the loss.",
                    "判定: Bをそのまま採用するのは避けてください。偶然では説明しにくい悪化があります。"),
    "v_possible_regression": ("Verdict: hold B. Some results got worse, but it could be chance.",
                              "判定: Bの採用は保留。悪化した結果がありますが、偶然の可能性も残ります。"),
    "v_incomplete": ("Verdict: undecided. Some observations are missing.",
                     "判定: 保留。観測値が足りません。"),
    "v_improved": ("Verdict: B is better on these cases, with no losses seen.",
                   "判定: このケース群ではBが改善。悪化は見つかっていません。"),
    "v_promising": ("Verdict: B looks better, but it could be chance.",
                    "判定: Bが優勢。ただし偶然の可能性も残ります。"),
    "v_no_difference": ("Verdict: no difference seen. This does not prove they are equal.",
                        "判定: 差は見つかりません（同等と証明されたわけではありません）。"),
    "b_different_model": ("The models differ.", "モデルが違います。"),
    "b_different_environment": ("The environments differ.", "環境が違います。"),
    "b_different_budget": ("The budgets differ.", "予算が違います。"),
    "b_unknown_model": ("The exact model version is unknown.", "モデルの正確な版が不明です。"),
    "b_unknown_environment": ("The environment is unknown.", "環境が不明です。"),
    "b_unknown_budget": ("The budget is unknown.", "予算が不明です。"),
    "b_unknown_variant": ("What changed is not recorded.", "何を変えたかの記録がありません。"),
    "b_identical_variant": ("A and B have the same variant.", "AとBのvariantが同じです。"),
    "b_unequal_trials": ("The number of trials differs.", "試行の回数がそろっていません。"),
    "rate": ("{arm}: {passed}/{trials} trials passed ({pct})", "{arm}: {trials}回中{passed}回合格（{pct}）"),
    "diff": ("B - A: {delta} points", "B − A: {delta}ポイント"),
    "p_chance": (" (the total alone could easily be chance, p = {p})",
                 "（合計の差だけなら偶然でも出る程度です。p = {p}）"),
    "p_clear": (" (the total is unlikely to be chance, p = {p})",
                "（合計の差は偶然では出にくいです。p = {p}）"),
    "reach": ("Share of observed reach: A {a} -> B {b} (counts {n} of {total} case(s), those A or B "
              "passed every trial; not a share of the model's limit)",
              "引き出し率: A {a} → B {b}（全{total}件のうち、AかBが全試行合格した{n}件が分母。"
              "モデルの限界に対する割合ではありません）"),
    "case": ("Case", "ケース"), "change": ("Change", "変化"),
    "better": ("better", "改善"), "worse": ("worse", "悪化"), "same": ("same", "同じ"),
    "maybe_worse": ("worse?", "悪化？"),
    "notes_b": ("Failed or unknown in B", "Bの不合格・未確認"),
    "unclear": ("undecided", "保留"),
    "failed": ("{check} failed {n}/{trials}", "{check} 未達 {n}/{trials}"),
    "missing": ("{check} unknown {n}/{trials}", "{check} 未確認 {n}/{trials}"),
    "blocked": (" (needs {name})", "（{name}の達成が前提）"),
    "check_loss": ("{check} passes {a} -> {b}", "{check} 合格 {a}→{b}"),
    "steady": ("{n} more case(s) passed every trial.", "ほか{n}件は全試行で合格。"),
    "neither": ("Neither A nor B passed every trial of: {cases}",
                "AもBも全試行合格にならなかったケース: {cases}"),
    "across": ("Lost across cases: {check} ({cases})", "複数のケースにまたがる悪化: {check}（{cases}）"),
    "and_more": ("{names} and {n} more", "{names} ほか{n}件"),
    "rerun_hint": ("  Blank file for that run: repeat this command with --rerun > rerun.json",
                   "  その試し直し用の記入ファイル: 同じコマンドに --rerun > rerun.json を付けて実行"),
    "no_rerun": ("--rerun needs an A/B or single-condition file, not a session",
                 "--rerunはA/B比較か単一条件のファイルで使います（sessionは不可）"),
    "f_variant": ("variant (what you changed)", "variant（何を変えたか）"),
    "f_results": ("the results (each null)", "各試行の結果（nullの部分）"),
    "f_model": ("setup.model (an exact version, not latest)", "setup.model（latestではなく正確な版）"),
    "h_session": ("Original requirements: {first} -> {final} of {n} met",
                  "当初の要件{n}件: 達成 {first}→{final}件"),
    "t_preserved": ("kept", "維持"), "t_recovered": ("fixed", "改善"),
    "t_newly_verified": ("newly verified", "新たに達成を確認"),
    "t_regressed": ("worse", "悪化"), "t_still_failing": ("still failing", "未達のまま"),
    "t_newly_observed_failure": ("failure found", "新たに未達を確認"),
    "t_lost_evidence": ("met at first, now unverified", "初回は達成、今は未確認"),
    "t_unconfirmed_fix": ("failed at first, now unverified", "初回は未達、今は未確認"),
    "t_still_unknown": ("unverified", "未確認のまま"),
    "added": ("Added later", "後から増えた要件"), "events_label": ("Between deliveries", "途中の出来事"),
    "none": ("none", "なし"),
    "pass": ("met", "達成"), "fail": ("not met", "未達"), "unknown": ("unverified", "未確認"),
    # Next steps
    "n_restore": ("Compare the last passing and first failing output, undo that difference, rerun.",
                  "合格した出力と失敗した出力を見比べ、原因になった差分を戻して再実行してください。"),
    "n_confirm_loss": ("Before adopting B, rerun only {cases} in fresh sessions{trials}.",
                       "Bを採用する前に、{cases}だけを新しいセッションで試し直してください{trials}。"),
    "n_confirm_gain": ("Before adopting B, rerun every case with both A and B in fresh sessions{trials}.",
                       "Bを採用する前に、全ケースをAとBの両方、新しいセッションで試し直してください{trials}。"),
    "these": ("the cases that got worse", "悪化したケース"), "this": ("this case", "このケース"),
    "trials": (" (about {n} trials per case and arm if these rates hold)",
               "（今の合格率が続くなら、各案1ケースあたり{n}回が目安）"),
    "trials_many": (" (more than {n} trials per case and arm if these rates hold)",
                    "（今の合格率が続くなら、各案1ケースあたり{n}回を超える見込み）"),
    "n_repair": ("Reproduce this failure, change one thing, rerun the same check.",
                 "この失敗を再現し、1か所だけ変えて同じ条件で確かめてください。"),
    "n_stabilize": ("Passes only sometimes. Find the first step where a passing and a failing attempt differ.",
                    "合否が安定していません。成功と失敗の記録を並べ、最初に分かれた手順を探してください。"),
    "n_verify": ("Get this measurement on the input that was requested.",
                 "依頼どおりの入力で、この値を確認してください。"),
    "n_fill": ("Fill in {fields}, then score again.", "{fields}を記入して、もう一度集計してください。"),
    "n_match_controls": ("Make {fields} the same for A and B, then rerun both.",
                         "AとBで{fields}をそろえて、両案を再実行してください。"),
    "n_change_variant": ("Write what differs in B under candidate.variant.",
                         "Bで何を変えたかを candidate.variant に書いてください。"),
    "n_equalize": ("Give A and B the same number of trials in: {cases}",
                   "次のケースはAとBの試行回数をそろえてください: {cases}"),
    "n_prevent_rework": ("Have this checked before the first delivery next time.",
                         "次回は、最初の提出前にこの条件を確認させてください。"),
    "n_holdout": ("Confirm on cases that were not used to write the change.",
                  "変更を考えるときに使っていないケースで確かめてください。"),
    "n_preserve": ("Nothing to fix in these results.", "この結果から直すところはありません。"),
    # Template guide
    "guide": ("Replace each null under setup, variant and results. Leave null if you did not observe it.\n"
              "Edit the checks to match the request, then run: liftprobe.py FILE",
              "setup、variant、結果のnullを埋めてください。確認していない値はnullのままにします。\n"
              "合格条件を依頼に合わせて直し、liftprobe.py ファイル名 で集計します。"),
}
LANG = 0


def t(key, **values):
    return TEXT[key][LANG].format(**values)


class Invalid(ValueError):
    """Bad input. Messages name fields, never recorded values."""


# ---------------------------------------------------------------- validation

def label(value):
    return (isinstance(value, str) and value.strip() == value and bool(value)
            and all(unicodedata.category(c)[0] != "C" and c not in "\u2028\u2029" for c in value))


def number(value):
    return type(value) in (int, float) and -1e300 < value < 1e300  # Also rejects NaN.


def shown(name):
    name = name if label(name) else ascii(name)
    return name if len(name) <= 60 else name[:57] + "..."


class Validator:
    """Collect every problem so that the user can fix the file in one pass."""

    def __init__(self):
        self.errors, self.warnings = [], []

    def need(self, condition, where, key, **values):
        if not condition:
            self.errors.append((where + ": " if where else "") + t(key, **values))
        return bool(condition)

    def fields(self, obj, required, optional, where):
        if not self.need(isinstance(obj, dict), where, "object"):
            return False
        before = len(self.errors)
        for name in required:
            self.need(name in obj, where, "missing_field", name=name)
        self.known(obj, (*required, *optional), where)
        return len(self.errors) == before

    def known(self, obj, names, where):
        for name in obj:
            close = difflib.get_close_matches(name, [n for n in names if n not in obj], 1)
            self.need(name in names, where, "unknown_field", name=shown(name),
                      hint=t("hint", name=shown(close[0])) if close else "")

    def check(self, spec, where):
        """Return a normalized check. A bare value means equals."""
        if not isinstance(spec, dict):
            spec = {"equals": spec}
        if not self.fields(spec, (), ("equals", "min", "max", "review", "tolerance", "requires"), where):
            return None
        kinds = spec.keys() & {"equals", "min", "max", "review"}
        ok = self.need(kinds, where, "operator")
        ok &= self.need(len(kinds) < 2 or kinds == {"min", "max"}, where, "operator_mix")
        if "equals" in spec:
            ok &= self.need(number(spec["equals"]) or isinstance(spec["equals"], (str, bool)),
                            where, "equals")
        if "review" in spec:
            ok &= self.need(label(spec["review"]), f"{where} > review", "label")
        bounds = [name for name in ("min", "max") if name in spec]
        for name in bounds:
            ok &= self.need(number(spec[name]), f"{where} > {name}", "number")
        if ok and len(bounds) == 2:
            ok &= self.need(spec["min"] <= spec["max"], where, "range")
        if "tolerance" in spec:
            ok &= self.need(number(spec["tolerance"]) and spec["tolerance"] >= 0
                            and number(spec.get("equals")), where, "tolerance")
        return spec if ok else None

    def checks(self, specs, where):
        if not self.need(isinstance(specs, dict), where, "object"):
            return None
        if not self.need(specs, where, "no_checks"):
            return None
        before, result = len(self.errors), {}
        for name, spec in specs.items():
            here = f"{where} > {shown(name)}"
            self.need(label(name), here, "label")
            result[name] = self.check(spec, here)
        for name, spec in result.items():
            if spec and "requires" in spec:
                target = spec["requires"]
                other = result.get(target) if isinstance(target, str) else None
                self.need(target != name and other and "requires" not in other,
                          f"{where} > {shown(name)}", "requires")
        return result if len(self.errors) == before else None

    def value(self, spec, value, where):
        if value is None:
            return
        if "review" in spec:
            self.need(isinstance(value, dict) and value.keys() == {"pass", "evidence"}
                      and type(value["pass"]) is bool and isinstance(value["evidence"], str)
                      and value["evidence"].strip(), where, "review")
        elif "equals" in spec:
            if self.need(number(value) or isinstance(value, (str, bool)), where, "scalar"):
                want, got = kind(spec["equals"]), kind(value)
                if want != got:
                    self.warnings.append(t("type_warning", where=where, want=t(want), got=t(got)))
        else:
            self.need(number(value), where, "number_or_null")

    def observations(self, checks, values, where):
        """Fill omitted checks with null so that a gap is never scored."""
        if not self.need(isinstance(values, dict), where, "object"):
            return {}
        self.known(values, checks, where)
        for name in checks.keys() & values.keys():
            self.value(checks[name], values[name], f"{where} > {shown(name)}")
        return {name: values.get(name) for name in checks}

    def finish(self):
        if self.errors:
            extra = len(self.errors) - MAX_ERRORS
            lines = self.errors[:MAX_ERRORS] + ([t("more_errors", n=extra)] if extra > 0 else [])
            raise Invalid("\n".join(lines))


def kind(value):
    return "bool" if isinstance(value, bool) else "text" if isinstance(value, str) else "num"


# ------------------------------------------------------------------- grading

def grade(spec, value):
    if value is None:
        return "unknown"
    if "review" in spec:
        passed = value["pass"]
    elif "equals" in spec:
        target = spec["equals"]
        # True == 1 in Python, but a typed result must not match across types.
        passed = kind(value) == kind(target) and (value == target or (
            kind(value) == "num" and near(value, target, spec.get("tolerance", 0))))
    else:
        low, high = spec.get("min"), spec.get("max")
        passed = ((low is None or value >= low or near(value, low))
                  and (high is None or value <= high or near(value, high)))
    return "pass" if passed else "fail"


def near(value, target, tolerance=0):
    """Absorb binary rounding such as 0.1 + 0.2. Integers stay exact."""
    rounding = 0
    if float in (type(value), type(target), type(tolerance)):
        rounding = 1e-12 * max(abs(value), abs(target))
    return abs(value - target) <= tolerance + rounding


def grade_checks(checks, values):
    results = {name: grade(spec, values[name]) for name, spec in checks.items()}
    blocked = {name: spec["requires"] for name, spec in checks.items()
               if "requires" in spec and results[spec["requires"]] != "pass"}
    return {name: "unknown" if name in blocked else status
            for name, status in results.items()}, blocked


def tally(statuses):
    statuses = list(statuses)
    return {key: statuses.count(key) for key in ("pass", "fail", "unknown")}


def summarize_case(checks, trials):
    graded = [grade_checks(checks, trial) for trial in trials]
    outcomes, issues, gaps = [], [], 0
    for index, (results, blocked) in enumerate(graded, 1):
        failed = [name for name, status in results.items() if status == "fail"]
        missing = [name for name, status in results.items() if status == "unknown"]
        # One failed check settles the trial, whatever else is missing.
        outcomes.append("fail" if failed else "unknown" if missing else "pass")
        # A check blocked by a failed prerequisite is settled. No observation could fill it.
        gaps += sum(blocked.get(name, name) not in failed for name in missing)
        if failed or missing:
            issues.append({"trial": index, "failed": failed, "missing": missing,
                           "blocked_by": blocked})
    return {**tally(outcomes), "trials": len(trials), "gaps": gaps, "issues": issues,
            "checks": {name: tally(results[name] for results, _ in graded) for name in checks}}


def summarize_arm(cases, arm):
    rows = [case[arm] for case in cases]
    total = {key: sum(row[key] for row in rows) for key in ("pass", "fail", "unknown", "trials", "gaps")}
    checks = {key: sum(check[key] for row in rows for check in row["checks"].values())
              for key in ("pass", "fail", "unknown")}
    low, high = (percent(n, total["trials"]) for n in (total["pass"], total["pass"] + total["unknown"]))
    return {**total, "pass_pct": low if low == high else None, "pass_pct_range": [low, high],
            "checks": checks}


def percent(part, whole):
    return round(100 * part / whole, 4)


# ---------------------------------------------------------------- comparison

def spread(a, b, n):
    """P(B passes) when a + b passes fall at random on 2n trials."""
    total, every = a + b, math.comb(2 * n, n)
    low = max(0, total - n)
    return low, [math.comb(total, k) * math.comb(2 * n - total, n - k) / every
                 for k in range(low, min(n, total) + 1)]


def null_odds(strata):
    """Distribution of B's total passes when passes are shuffled within each case."""
    odds, start = [1.0], 0
    for a, b, n in strata:
        low, step = spread(a, b, n)
        start += low
        merged = [0.0] * (len(odds) + len(step) - 1)
        for i, x in enumerate(odds):
            for j, y in enumerate(step):
                merged[i + j] += x * y
        odds = merged
    return start, odds


def moving(strata):
    """Cases whose result could have fallen either way."""
    return [(a, b, n) for a, b, n in strata if 0 < a + b < 2 * n]


def variance(strata):
    return sum((a + b) * (2 * n - a - b) / (4 * (2 * n - 1)) for a, b, n in strata)


def loss_p(strata):
    """One-sided exact p-value for B passing this rarely."""
    strata = moving(strata)
    if not strata:
        return 1.0
    if sum(n for *_, n in strata) > 1500:  # Exact convolution gets slow; the normal limit is close.
        gap = sum(a - b for a, b, _ in strata) / 2
        return 0.5 * math.erfc((gap - 0.5) / math.sqrt(2 * variance(strata)))
    start, odds = null_odds(strata)
    return min(1.0, sum(odds[:sum(b for _, b, _ in strata) - start + 1]))


def overall_p(strata):
    """Two-sided p-value. Labels are shuffled within each case only."""
    strata = moving(strata)
    if not strata:
        return 1.0
    gap = abs(sum(b - a for a, b, _ in strata)) / 2
    if sum(n for *_, n in strata) > 1500:
        return math.erfc(max(0, gap - 0.5) / math.sqrt(2 * variance(strata)))
    start, odds = null_odds(strata)
    center = sum(a + b for a, b, _ in strata) / 2
    return min(1.0, sum(x for k, x in enumerate(odds, start) if abs(k - center) >= gap - 1e-9))


def best_p(strata):
    """The smallest loss p-value these pass totals could ever give."""
    return loss_p([(min(a + b, n), a + b - min(a + b, n), n) for a, b, n in strata])


def threshold(floors):
    """Tarone's correction: divide ALPHA only by the tests that could reach significance."""
    floors = sorted(floors)
    for k in range(1, len(floors) + 1):
        if bisect.bisect_right(floors, ALPHA / k + 1e-12) <= k:
            return ALPHA / k
    return ALPHA


def trials_needed(strata, test, goal=ALPHA, start=2):
    """Smallest repeat count that would settle the question at the same pass rates."""
    most = max((n for *_, n in strata), default=0)
    for factor in range(start, MAX_TRIALS // most + 1 if most else 0):
        if test([(a * factor, b * factor, n * factor) for a, b, n in strata]) <= goal + 1e-12:
            return most * factor
    return None


def bounds(counts):
    return counts["pass"], counts["pass"] + counts["unknown"]


def outcome_vector(row, name):
    """Per-trial results of one check, or of the whole case when name is None."""
    issues = {issue["trial"]: issue for issue in row["issues"]}
    vector = []
    for trial in range(1, row["trials"] + 1):
        issue = issues.get(trial, {"failed": [], "missing": []})
        failed, missing = issue["failed"], issue["missing"]
        if name is None:
            vector.append("F" if failed else "?" if missing else "P")
        else:
            vector.append("F" if name in failed else "?" if name in missing else "P")
    return "".join(vector)


def check_bounds(a, b, name):
    """Passes of A and B for one check, missing values counted against a claim of loss."""
    return bounds(a["checks"][name])[0], bounds(b["checks"][name])[1], a["trials"]


def shared_checks(cases):
    """Checks that move in more than one case, which small cases can only show together."""
    names = dict.fromkeys(name for case in cases for name in case["baseline"]["checks"])
    for name in names:
        rows = {case["id"]: check_bounds(case["baseline"], case["candidate"], name)
                for case in cases if name in case["baseline"]["checks"]}
        if len(moving(rows.values())) > 1:
            yield name, rows


def loss_threshold(cases):
    """One significance level for every per-case and per-check loss test of this file."""
    floors = []
    for case in cases:
        a, b = case["baseline"], case["candidate"]
        tests = {(outcome_vector(a, None), outcome_vector(b, None)):
                 (bounds(a)[0], bounds(b)[1], a["trials"])}
        for name in a["checks"]:
            tests[outcome_vector(a, name), outcome_vector(b, name)] = check_bounds(a, b, name)
        floors += [best_p([row]) for row in tests.values()]
    floors += [best_p(list(rows.values())) for _, rows in shared_checks(cases)]
    return threshold(floors)


def compare_case(case, level):
    """Classify one case. Missing observations take the value least favorable to a claim."""
    a, b = case["baseline"], case["candidate"]
    n, (a_low, a_high), (b_low, b_high) = a["trials"], bounds(a), bounds(b)
    change = ("better" if b_low > a_high else "worse" if b_high < a_low
              else "unclear" if a["unknown"] or b["unknown"] else "same")
    pairs = [(a_low, b_high)] if change == "worse" else []
    checks = []
    for name in a["checks"]:
        before, after, _ = check_bounds(a, b, name)
        if after < before:
            pairs.append((before, after))
            checks.append({"check": name, "baseline": before, "candidate": after})
    if not pairs:
        return change, None
    checks.sort(key=lambda item: item["candidate"] - item["baseline"])
    p, pair = min((loss_p([(x, y, n)]), (x, y)) for x, y in pairs)
    return change, {"case": case["id"], "checks": checks, "p_value": round(p, 4),
                    "clear": p <= level + 1e-12, "trials_needed": None, "_pair": (*pair, n)}


def plan_reruns(losses):
    """Trials that would settle each open loss when only those cases are run again."""
    unclear = [loss for loss in losses if not loss["clear"]]
    names = [item["check"] for loss in unclear for item in loss["checks"]]
    tests = (sum(max(1, len(loss["checks"])) for loss in unclear)
             + sum(names.count(name) > 1 for name in set(names)))
    for loss in losses:
        pair = loss.pop("_pair")
        if not loss["clear"]:
            loss["trials_needed"] = trials_needed([pair], loss_p, ALPHA / tests, start=1)


def compare(cases, totals):
    level = loss_threshold(cases)
    changes, losses = {"better": [], "worse": [], "same": [], "unclear": []}, []
    for case in cases:
        change, loss = compare_case(case, level)
        changes[change].append(case["id"])
        if loss:
            losses.append(loss)
    losses.sort(key=lambda loss: loss["p_value"])
    plan_reruns(losses)
    across = []
    for name, rows in shared_checks(cases):
        p = loss_p(list(rows.values()))
        if p <= level + 1e-12:
            across.append({"check": name, "p_value": round(p, 4),
                           "cases": [case for case, (x, y, _) in rows.items() if y < x]})
    a, b = (totals[arm] for arm in ARMS)
    settled = not (a["unknown"] or b["unknown"])
    low, high = (percent(x - y, a["trials"]) for x, y in (
        (b["pass"], a["pass"] + a["unknown"]), (b["pass"] + b["unknown"], a["pass"])))
    strata = [(case["baseline"]["pass"], case["candidate"]["pass"], case["baseline"]["trials"])
              for case in cases]
    p = overall_p(strata) if settled else None
    delta = low if settled else None
    if across or any(loss["clear"] for loss in losses) or (settled and delta < 0 and p <= ALPHA):
        verdict = "regressed"
    elif losses:
        verdict = "possible_regression"
    elif a["gaps"] or b["gaps"]:
        verdict = "incomplete"
    elif delta > 0:
        verdict = "improved" if p <= ALPHA else "promising"
    else:
        verdict = "no_difference"
    needed = trials_needed(moving(strata), overall_p) if verdict == "promising" else None
    groups = coverage = None
    if settled:
        groups = {"both": [], "baseline_only": [], "candidate_only": [], "neither": []}
        for case, (x, y, n) in zip(cases, strata):
            groups[{(1, 1): "both", (1, 0): "baseline_only", (0, 1): "candidate_only",
                    (0, 0): "neither"}[x == n, y == n]].append(case["id"])
        either = len(cases) - len(groups["neither"])
        if either:
            coverage = {"baseline": either - len(groups["candidate_only"]),
                        "candidate": either - len(groups["baseline_only"]), "either": either}
    sizes = {n for *_, n in strata}
    return {"verdict": verdict, "trials_per_case": sizes.pop() if len(sizes) == 1 else None,
            "delta_pp": delta, "delta_pp_range": [low, high],
            "p_value": None if p is None else round(p, 4), "trials_needed": needed,
            "improved": changes["better"], "regressed": changes["worse"], "undecided": changes["unclear"],
            "losses": losses, "loss_threshold": round(level, 6), "check_losses": across,
            "all_pass": groups, "observed_coverage": coverage}


def unequal(cases):
    """Cases may differ from each other, but A and B must match within each one."""
    return [case["id"] for case in cases if case["baseline"]["trials"] != case["candidate"]["trials"]]


def blockers(setups, cases):
    a, b = (setups[arm] for arm in ARMS)

    def unknown(key, value):
        value = (value or "?").casefold()
        return (value in {"unknown", "?", "n/a", "latest", "不明", "未確認"}
                or key == "model" and value.endswith(("-latest", ":latest", "@latest", "/latest")))

    reasons = []
    for key in (*FIXED, "variant"):
        if unknown(key, a[key]) or unknown(key, b[key]):
            reasons.append(f"unknown_{key}")
        elif key in FIXED and a[key] != b[key]:
            reasons.append(f"different_{key}")
        elif key == "variant" and a[key] == b[key]:
            reasons.append("identical_variant")
    if unequal(cases):
        reasons.append("unequal_trials")
    return reasons


# ---------------------------------------------------------------- next steps

def missing_step(cases, arms):
    for arm in arms:
        for case in cases:
            for issue in case[arm]["issues"]:
                for name in issue["missing"]:
                    source = issue["blocked_by"].get(name, name)
                    if source not in issue["failed"]:
                        return {"kind": "verify", "case": case["id"], "check": source,
                                "arm": arm, "trial": issue["trial"]}
    return None


def failure_step(cases, arm):
    """Most frequent failure first. Ties follow input order."""
    failing = [case for case in cases if case[arm]["fail"]]
    if not failing:
        return None
    case = max(failing, key=lambda item: item[arm]["fail"] / item[arm]["trials"])
    checks = case[arm]["checks"]
    return {"kind": "stabilize" if case[arm]["pass"] else "repair", "case": case["id"],
            "check": max(checks, key=lambda name: checks[name]["fail"]), "arm": arm}


def blank(result):
    """True when nothing has been observed yet."""
    return not any(row["checks"][key] for row in result["totals"].values() for key in ("pass", "fail"))


def blocked_step(result):
    reasons, empty = result["blockers"], blank(result)
    fields = [key[len("unknown_"):] for key in reasons if key.startswith("unknown_")]
    if empty:
        fields.append("results")
    if fields:
        return {"kind": "fill", "fields": fields}
    different = [key[len("different_"):] for key in reasons if key.startswith("different_")]
    if different:
        return {"kind": "match_controls", "fields": different}
    if "identical_variant" in reasons:
        return {"kind": "change_variant"}
    return {"kind": "equalize", "cases": unequal(result["cases"])}


def experiment_step(result):
    pair, cases, arms = result["comparison"], result["cases"], list(result["totals"])
    if result["blockers"] or blank(result):
        return blocked_step(result)
    if pair:
        clear = [loss for loss in pair["losses"] if loss["clear"]]
        if pair["verdict"] == "regressed":
            if clear or pair["losses"] and not pair["check_losses"]:
                loss = (clear or pair["losses"])[0]
                step = {"kind": "restore", "case": loss["case"]}
                if loss["checks"]:
                    step["check"] = loss["checks"][0]["check"]
                return step
            across = pair["check_losses"][0]
            return {"kind": "restore", "check": across["check"], "cases": across["cases"]}
        if pair["losses"]:
            loss = pair["losses"][0]
            step = {"kind": "confirm_loss", "case": loss["case"]}
            if loss["checks"]:
                step["check"] = loss["checks"][0]["check"]
            needed = [item["trials_needed"] for item in pair["losses"]]
            step["trials"] = None if None in needed else max(needed)
            if len(needed) > 1:
                step["cases"] = [item["case"] for item in pair["losses"]]
            return step
        if pair["verdict"] == "incomplete":
            return missing_step(cases, reversed(arms)) or failure_step(cases, arms[-1])
        if pair["verdict"] == "promising":
            return {"kind": "confirm_gain", "trials": pair["trials_needed"]}
    return (failure_step(cases, arms[-1]) or missing_step(cases, arms)
            or {"kind": "holdout" if pair and pair["verdict"] == "improved" else "preserve"})


def session_step(result):
    groups, blocked = result["transitions"], result["final"]["blocked_by"]
    added = {status: [name for name, value in result["added"].items() if value == status]
             for status in ("fail", "unknown")}
    for kind_, names in (
            ("restore", groups["regressed"]),
            ("repair", groups["still_failing"] + groups["newly_observed_failure"] + added["fail"]),
            ("verify", groups["unconfirmed_fix"] + groups["lost_evidence"] + groups["still_unknown"]
             + added["unknown"]),
            ("prevent_rework", groups["recovered"])):
        if names:
            name = names[0]
            return {"kind": kind_, "check": blocked.get(name, name) if kind_ == "verify" else name}
    return {"kind": "preserve"}


# --------------------------------------------------------------------- input

TRANSITIONS = {
    ("pass", "fail"): "regressed",
    ("fail", "fail"): "still_failing",
    ("unknown", "fail"): "newly_observed_failure",
    ("fail", "unknown"): "unconfirmed_fix",
    ("pass", "unknown"): "lost_evidence",
    ("unknown", "unknown"): "still_unknown",
    ("fail", "pass"): "recovered",
    ("unknown", "pass"): "newly_verified",
    ("pass", "pass"): "preserved",
}


def checkpoint(checks, observations):
    status, blocked = grade_checks(checks, observations)
    return {"checks": status, "counts": tally(status.values()), "blocked_by": blocked}


def evaluate_session(data, valid):
    if not valid.fields(data, ("mode", "checks", "first", "final"), ("version", "events", "added"), ""):
        valid.finish()
    checks = valid.checks(data["checks"], "checks")
    if checks:
        first, final = (valid.observations(checks, data[key], key) for key in ("first", "final"))
    events, added = data.get("events"), data.get("added", {})
    if "events" in data:
        valid.need(isinstance(events, list) and all(event in EVENTS for event in events),
                   "events", "events", names=", ".join(EVENTS))
    later = {}
    if valid.need(isinstance(added, dict), "added", "object"):
        for name, item in added.items():
            where = f"added > {shown(name)}"
            valid.need(label(name), where, "label")
            valid.need(not checks or name not in checks, where, "added_name")
            if valid.fields(item, ("check",), ("value",), where):
                spec = valid.check(item["check"], where)
                if spec and valid.need("requires" not in spec, where, "requires"):
                    valid.value(spec, item.get("value"), where)
                    later[name] = spec, item.get("value")
    valid.finish()
    first, final = checkpoint(checks, first), checkpoint(checks, final)
    groups = {key: [] for key in TRANSITIONS.values()}
    for name in checks:
        groups[TRANSITIONS[first["checks"][name], final["checks"][name]]].append(name)
    result = {"version": 2, "mode": "session", "first": first, "final": final, "transitions": groups,
              "added": {name: grade(*item) for name, item in later.items()}, "events": events,
              "comparison": None, "blockers": ["dependent_revisions"], "warnings": valid.warnings}
    result["next_step"] = session_step(result)
    return result


def evaluate_experiment(data, valid):
    arms = ARMS if "candidate" in data else ARMS[:1]
    if not valid.fields(data, (*arms, "cases"), ("version", "setup", "checks"), ""):
        valid.finish()
    setups = {}
    shared = data.get("setup", {})
    if valid.fields(shared, (), FIXED, "setup"):
        for arm in arms:
            if valid.fields(data[arm], (), (*FIXED, "variant"), arm):
                setups[arm] = {key: None for key in (*FIXED, "variant")} | shared | data[arm]
                for key, value in setups[arm].items():
                    valid.need(value is None or label(value), f"{arm} > {key}", "label_or_null")
    common = valid.checks(data["checks"], "checks") if "checks" in data else None
    cases, seen = [], set()
    if valid.need(isinstance(data["cases"], list) and data["cases"], "cases", "no_cases"):
        for index, item in enumerate(data["cases"], 1):
            where = f"cases[{index}]"
            if not valid.fields(item, ("id", *arms) if "checks" in data else ("id", "checks", *arms),
                                ("checks",), where):
                continue
            if valid.need(label(item["id"]), f"{where} > id", "label"):
                where += " " + shown(item["id"])
                valid.need(item["id"] not in seen, where, "duplicate_id")
                seen.add(item["id"])
            checks = valid.checks(item["checks"], f"{where} > checks") if "checks" in item else common
            if not checks:
                continue
            case = {"id": item["id"]}
            for arm in arms:
                here = f"{where} > {arm}"
                if valid.need(isinstance(item[arm], list) and item[arm], here, "no_trials"):
                    trials = [valid.observations(checks, trial, f"{here} #{number_}")
                              for number_, trial in enumerate(item[arm], 1)]
                    if not valid.errors:
                        case[arm] = summarize_case(checks, trials)
            cases.append(case)
    valid.finish()
    totals = {arm: summarize_arm(cases, arm) for arm in arms}
    reasons = blockers(setups, cases) if len(arms) == 2 else []
    pair = compare(cases, totals) if len(arms) == 2 and not reasons else None
    result = {"version": 2, "mode": "experiment", "totals": totals, "comparison": pair,
              "blockers": reasons, "cases": cases, "warnings": valid.warnings}
    result["next_step"] = experiment_step(result)
    return result


def evaluate(data):
    valid = Validator()
    if valid.need(isinstance(data, dict), "", "object"):
        version = data.get("version", 1)
        valid.need(type(version) is int and version == 1, "", "version")
        valid.need("mode" not in data or data["mode"] == "session", "", "mode")
    valid.finish()
    return (evaluate_session if "mode" in data else evaluate_experiment)(data, valid)


def unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise Invalid(t("duplicate_key", name=shown(key)))
        result[key] = value
    return result


def reject_constant(_):
    raise Invalid(t("non_finite"))


def load(name):
    try:
        raw = sys.stdin.buffer.read() if name == "-" else Path(name).read_bytes()
    except OSError:
        raise Invalid(t("no_file", name=shown(name))) from None
    # Windows PowerShell redirects as UTF-16.
    wide = raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    try:
        return json.loads(raw.decode("utf-16" if wide else "utf-8-sig"),
                          object_pairs_hook=unique, parse_constant=reject_constant)
    except UnicodeDecodeError:
        raise Invalid(t("encoding")) from None
    except json.JSONDecodeError as exc:
        raise Invalid(t("json", line=exc.lineno, col=exc.colno, why=exc.msg)) from None
    except Invalid:
        raise
    except (RecursionError, ValueError):
        raise Invalid(t("json_depth")) from None


# -------------------------------------------------------------------- output

def width(text):
    return sum(2 if unicodedata.east_asian_width(c) in "WF" else 1 for c in text)


def table(rows):
    sizes = [max(width(row[i]) for row in rows) for i in range(len(rows[0]))]
    return ["  " + "  ".join(cell + " " * (size - width(cell)) for cell, size in zip(row, sizes)).rstrip()
            for row in rows]


def percent_text(low, high):
    return f"{low:.4g}%" if low == high else f"{low:.4g}-{high:.4g}%"


def listed(names, limit=5):
    text = ", ".join(names[:limit])
    return t("and_more", names=text, n=len(names) - limit) if len(names) > limit else text


def next_line(step):
    values = {}
    if "trials" in step:
        values["trials"] = t("trials", n=step["trials"]) if step["trials"] else t("trials_many", n=MAX_TRIALS)
    if "fields" in step:
        fill = step["kind"] == "fill"
        names = [(t("f_" + key) if "f_" + key in TEXT else "setup." + key) if fill else key
                 for key in step["fields"]]
        values["fields"] = ("、" if LANG else ", ").join(names)
    if step["kind"] == "equalize":
        values["cases"] = listed(step["cases"])
    if step["kind"] == "confirm_loss":
        values["cases"] = t("these" if "cases" in step else "this")
    if step["kind"] == "restore" and "cases" in step:
        target = f"{step['check']}: {listed(step['cases'])}"
    elif step["kind"] == "confirm_loss" and "cases" in step:
        target = listed(step["cases"])
    else:
        target = " / ".join(str(step[key]) for key in ("case", "check") if key in step)
    text = TEXT["n_" + step["kind"]][LANG]
    return t("next") + (f"[{target}] " if target else "") + text.format(**values)


def render_session(result):
    first, final = (result[key]["counts"] for key in ("first", "final"))
    lines = [t("h_session", first=first["pass"], final=final["pass"], n=sum(first.values())),
             next_line(result["next_step"]), ""]
    rows = []
    for group, names in result["transitions"].items():
        for name in names:
            source = result["final"]["blocked_by"].get(name)
            rows.append((name, t("t_" + group) + (t("blocked", name=source) if source else "")))
    lines += table(rows)
    if result["added"]:
        lines.append(t("added") + ": " + ", ".join(f"{name} ({t(status)})"
                                                 for name, status in result["added"].items()))
    if result["events"] is not None:
        lines.append(t("events_label") + ": " + (", ".join(result["events"]) or t("none")))
    return lines


def case_notes(case, arm, loss):
    """Name what broke. Losses come first, then failures left in the current arm."""
    row, notes, seen = case[arm], [], set()
    for item in loss["checks"] if loss else []:
        notes.append(t("check_loss", check=item["check"], a=item["baseline"], b=item["candidate"]))
        seen.add(item["check"])
    blocked = {k: v for issue in row["issues"] for k, v in issue["blocked_by"].items()}
    for status, key in (("fail", "failed"), ("unknown", "missing")):
        for name, counts in row["checks"].items():
            if counts[status] and name not in seen:
                notes.append(t(key, check=name, n=counts[status], trials=row["trials"])
                             + (t("blocked", name=blocked[name])
                                if status == "unknown" and name in blocked else ""))
    return ", ".join(notes)


def score_text(row):
    low, high = bounds(row)
    return f"{low}/{row['trials']}" if low == high else f"{low}-{high}/{row['trials']}"


ORDER = {"maybe_worse": 0, "worse": 0, "unclear": 1, "better": 2, "same": 3}


def render_experiment(result):
    pair, totals, cases = result["comparison"], result["totals"], result["cases"]
    paired = len(totals) == 2
    lines = []
    if pair:
        lines.append(t("v_" + pair["verdict"]))
    elif paired:
        lines.append(t("h_blocked", reasons=("" if LANG else " ").join(
            t("b_" + reason) for reason in result["blockers"])))
    else:
        row = totals["baseline"]
        lines.append(t("h_single", passed=row["pass"], trials=row["trials"],
                       open=t("open", n=row["unknown"]) if row["unknown"] else ""))
    lines.append(next_line(result["next_step"]))
    if result["next_step"]["kind"] in ("confirm_loss", "confirm_gain"):
        lines.append(t("rerun_hint"))
    if blank(result):
        return lines  # A table of zeroes would only hide the next step.
    lines.append("")
    if paired:
        for name, row in zip("AB", totals.values()):
            low, high = bounds(row)
            lines.append(t("rate", arm=name, passed=low if low == high else f"{low}-{high}",
                           trials=row["trials"], pct=percent_text(*row["pass_pct_range"])))
    if pair:
        low, high = pair["delta_pp_range"]
        p = pair["p_value"]
        lines.append(t("diff", delta=f"{low:+.4g}" if low == high else f"{low:+.4g} … {high:+.4g}")
                     + ("" if p is None else t("p_clear" if p <= ALPHA else "p_chance",
                                               p="<0.001" if p < 0.001 else f"{p:.2g}")))
        reach = pair["observed_coverage"]
        if reach:
            a, b = (percent(reach[arm], reach["either"]) for arm in ARMS)
            lines.append(t("reach", a=percent_text(a, a), b=percent_text(b, b), n=reach["either"],
                           total=len(cases)))
    changes = {name: key for key, group in (("better", "improved"), ("worse", "regressed"),
                                            ("unclear", "undecided"))
               for name in (pair[group] if pair else [])}
    losses = {loss["case"]: loss for loss in pair["losses"]} if pair else {}
    current = list(totals)[-1]
    rows, steady = [], 0
    for case in cases:
        loss = losses.get(case["id"])
        if not loss and all(case[arm]["pass"] == case[arm]["trials"] for arm in totals):
            steady += 1
            continue
        change = ("worse" if loss["clear"] else "maybe_worse") if loss else changes.get(case["id"], "same")
        row = [case["id"], *(score_text(case[arm]) for arm in totals)]
        if pair:
            row.append(t(change))
        rows.append((ORDER[change], (*row, case_notes(case, current, loss))))
    rows = [row for _, row in sorted(rows, key=lambda item: item[0])]  # Losses first.
    if rows:
        head = (t("case"), *("AB" if paired else ("",)), *((t("change"),) if pair else ()),
                t("notes_b") if paired else "")
        lines.append("")
        lines += table([head, *rows] if paired else rows)
    if steady and rows:
        lines.append("  " + t("steady", n=steady))
    if pair:
        lines += [t("across", check=item["check"], cases=listed(item["cases"]))
                  for item in pair["check_losses"]]
        if pair["all_pass"] and pair["all_pass"]["neither"]:
            lines.append(t("neither", cases=listed(pair["all_pass"]["neither"])))
    return lines


def report(result):
    render = render_session if result["mode"] == "session" else render_experiment
    return "\n".join([*render(result), *(t("warning") + text for text in result["warnings"])])


def gate_status(result):
    if result["comparison"] is None:
        return 3
    return {"regressed": 1, "possible_regression": 4, "incomplete": 3}.get(
        result["comparison"]["verdict"], 0)


# ------------------------------------------------------------------ template

def parse_check(text):
    match = re.fullmatch(r"(.+?)(<=|>=|=|~)(.+)", text)
    if not match:
        raise argparse.ArgumentTypeError("use NAME=VALUE, NAME<=N, NAME>=N or NAME~CRITERION")
    name, sign, raw = (part.strip() for part in match.groups())
    try:
        value = json.loads(raw)
    except ValueError:
        value = raw
    if isinstance(value, (dict, list)) or value is None:
        value = raw
    # "a==1", "a=<5" and "a!=1" would otherwise become a check against odd text.
    if sign != "~" and (raw.startswith(("=", "<", ">")) or name.endswith(("!", "<", ">", "="))):
        raise argparse.ArgumentTypeError("use NAME=VALUE, NAME<=N, NAME>=N or NAME~CRITERION. "
                                         'Quote text that starts with =, < or >: NAME=\'"<b>"\'')
    return name, {{"<=": "max", ">=": "min", "=": "equals", "~": "review"}[sign]:
                  raw if sign == "~" else value}


def template(kind_, checks, ids, trials):
    rules, checks = checks or [("check-1", {"equals": True})], {}
    for name, spec in rules:
        merged = checks.get(name, {}) | spec
        if name in checks and (merged.keys() != {"min", "max"} or len(checks[name]) == 2):
            raise Invalid(t("duplicate_key", name=shown(name)))
        checks[name] = merged
    empty = dict.fromkeys(checks)
    if kind_ == "session":
        data = {"version": 1, "mode": "session", "checks": checks, "first": empty, "final": empty}
    else:
        arms = ARMS if kind_ == "ab" else ARMS[:1]
        data = {"version": 1, "setup": dict.fromkeys(FIXED),
                **{arm: {"variant": None} for arm in arms}, "checks": checks,
                "cases": [{"id": name, **{arm: [empty] * trials for arm in arms}}
                          for name in ids or ["case-1"]]}
    evaluate(data)  # Reject bad names or thresholds before the user fills in the file.
    return dump(data)


def dump(data):
    # One trial per line is easier to fill in than one value per line.
    return re.sub(r"\{[^{}\[\]]*\}", lambda m: re.sub(r"\n\s*", " ", m[0]),
                  json.dumps(data, indent=2, ensure_ascii=False))


def rerun(data, result):
    """A blank file for the next run, with the setup and checks of this one."""
    if result["mode"] == "session":
        raise Invalid(t("no_rerun"))
    pair, step = result["comparison"], result["next_step"]
    arms = [arm for arm in ARMS if arm in data]
    wanted, trials = None, None
    if step["kind"] == "confirm_loss":
        # Only what got worse: unrelated checks would raise the bar for the confirmation.
        wanted = {loss["case"]: [item["check"] for item in loss["checks"]] for loss in pair["losses"]}
        trials = step["trials"] or MAX_TRIALS
    elif step["kind"] == "confirm_gain":
        trials = step["trials"] or MAX_TRIALS
    cases = []
    for item, summary in zip(data["cases"], result["cases"]):
        if wanted is not None and item["id"] not in wanted:
            continue
        checks = item.get("checks", data.get("checks"))
        if wanted and wanted[item["id"]]:
            keep = dict.fromkeys(wanted[item["id"]])
            for name in list(keep):
                if isinstance(checks[name], dict) and "requires" in checks[name]:
                    keep[checks[name]["requires"]] = None
            checks = {name: spec for name, spec in checks.items() if name in keep}
        case = {"id": item["id"]}
        if "checks" in item or checks != data.get("checks"):
            case["checks"] = checks
        for arm in arms:
            count = trials or summary[arm]["trials"]
            case[arm] = [dict.fromkeys(checks)] * count
        cases.append(case)
    out = {"version": 1, **{key: data[key] for key in ("setup", *arms) if key in data}}
    if any("checks" not in case for case in cases):
        out["checks"] = data["checks"]
    out["cases"] = cases
    return dump(out)


def main():
    global LANG
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="examples:\n"
               "  liftprobe.py --init ab --case list --case search --check status=200 > run.json\n"
               "  liftprobe.py run.json\n"
               "  liftprobe.py run.json --rerun > rerun.json\n"
               "  liftprobe.py run.json --gate --json\n\n"
               "exit codes with --gate:\n"
               "  0 no loss seen   1 clear regression   2 invalid input\n"
               "  3 not comparable or incomplete   4 possible regression, rerun")
    parser.add_argument("input", nargs="?", help="JSON file, or - for stdin")
    parser.add_argument("--json", action="store_true", help="print structured results")
    parser.add_argument("--gate", action="store_true", help="set the exit code for CI")
    parser.add_argument("--lang", choices=("auto", "en", "ja"), default="auto",
                        help="report language (default: from the locale)")
    parser.add_argument("--init", choices=("single", "ab", "session"), help="print a blank input file")
    parser.add_argument("--rerun", action="store_true",
                        help="print a blank file for the next run that FILE calls for")
    parser.add_argument("--case", action="append", metavar="ID", help="with --init: case to include")
    parser.add_argument("--check", action="append", type=parse_check, metavar="RULE",
                        help="with --init: status=201, ms<=500, width>=1024, tone~CRITERION")
    parser.add_argument("--trials", type=int, metavar="N", help="with --init: trials per case")
    args = parser.parse_args()
    locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key)), "")
    LANG = int(args.lang == "ja" or (args.lang == "auto" and locale.startswith("ja")))
    # Files must be UTF-8 so that --init output can be read back on any locale.
    sys.stdout.reconfigure(errors="backslashreplace",
                           encoding=None if sys.stdout.isatty() else "utf-8")
    if bool(args.init) == bool(args.input):
        parser.error("give one input file, - for stdin, or --init")
    if args.init is None and (args.case or args.check or args.trials is not None):
        parser.error("--case, --check and --trials need --init")
    if args.rerun and (args.init or args.gate or args.json):
        parser.error("--rerun takes only an input file")
    if args.init == "session" and (args.case or args.trials is not None):
        parser.error("a session has no --case or --trials")
    if args.trials is not None and not 1 <= args.trials <= MAX_TRIALS:
        parser.error(f"--trials must be between 1 and {MAX_TRIALS}")
    try:
        if args.init:
            print(template(args.init, args.check, args.case, args.trials or (3 if args.init == "ab" else 1)))
            print(t("guide"), file=sys.stderr)
            return 0
        data = load(args.input)
        result = evaluate(data)
        if args.rerun:
            print(rerun(data, result))
            print(t("guide"), file=sys.stderr)
            return 0
    except Invalid as exc:
        print(exc, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else report(result))
    return gate_status(result) if args.gate else 0


if __name__ == "__main__":
    sys.exit(main())
