#!/usr/bin/env python3
"""Measure whether a skill, agent or instruction change helps, by running an agent on held-out tasks."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script's directory out.
import gate  # noqa: E402
import liftprobe  # noqa: E402

TEXT = {
    "agent": ("agent.command must be a list of text, with model and environment",
              "agent.commandは文字列のリストにし、modelとenvironmentも指定してください"),
    "missing": ("{where}: no such {kind}: {name}", "{where}: {kind}がありません: {name}"),
    "cases": ("cases must be a nonempty list with unique ids", "casesはidが重複しない1件以上のリストにしてください"),
    "no_auto": ("{where}: the contract needs at least one requirement with run",
                "{where}: 契約にはrunを持つ要件が1件以上必要です"),
    "exists": ("{name} already exists. Choose another --out", "{name} は既にあります。--outを変えてください"),
    "launch": ("Cannot start the agent: {why}", "エージェントを起動できません: {why}"),
    "broken": ("The agent exited with an error twice in a row. Stopped.\n{tail}",
               "エージェントが2回続けてエラー終了したため中止しました。\n{tail}"),
    "plan": ("{runs} agent run(s): {cases} case(s) x {arms} arm(s) x {trials} trial(s). Each may cost money.",
             "エージェントを{runs}回実行します（{cases}ケース × {arms}案 × {trials}回）。利用料がかかる場合があります。"),
    "placeholder": ("Replace MODEL in the suite with an exact model name before running.",
                    "実行する前に、suiteのMODELを正確なモデル名に置き換えてください。"),
    "manual": ("Not graded (manual): {names}", "採点対象外（手動確認の要件）: {names}"),
    "timeout": ("timed out", "時間切れ"),
    "error": ("agent error, recorded as unknown", "エージェントがエラー終了。未確認として記録"),
    "passed": ("passed", "合格"),
    "failed": ("failed: {names}", "不合格: {names}"),
}


def t(key, **values):
    return TEXT[key][liftprobe.LANG].format(**values)


class Invalid(liftprobe.Invalid):
    pass


def load_suite(path):
    base = Path(path).resolve().parent
    data = liftprobe.load(path)
    valid = liftprobe.Validator()
    arms = [arm for arm in liftprobe.ARMS if isinstance(data, dict) and arm in data]
    if not valid.fields(data, ("agent", "baseline", "cases"), ("version", "trials", "candidate"), ""):
        valid.finish()
    agent = data["agent"]
    if not (valid.fields(agent, ("command", "model", "environment"), ("timeout",), "agent")
            and isinstance(agent["command"], list) and agent["command"]
            and all(isinstance(part, str) for part in agent["command"])
            and liftprobe.label(agent["model"]) and liftprobe.label(agent["environment"])
            and liftprobe.number(agent.get("timeout", 600)) and agent.get("timeout", 600) > 0):
        valid.errors.append(t("agent"))
    trials = data.get("trials", 5)
    valid.need(type(trials) is int and 1 <= trials <= liftprobe.MAX_TRIALS, "trials", "number")

    def folder(where, name):
        if not isinstance(name, str) or not (base / name).is_dir():
            valid.errors.append(t("missing", where=where, kind="directory", name=liftprobe.shown(str(name))))
            return None
        return (base / name).resolve()

    overlays = {}
    for arm in arms:
        if valid.fields(data[arm], ("variant",), ("overlay",), arm):
            valid.need(liftprobe.label(data[arm]["variant"]), f"{arm} > variant", "label")
            overlays[arm] = folder(f"{arm} > overlay", data[arm]["overlay"]) if "overlay" in data[arm] else None
    cases, seen = [], set()
    if not isinstance(data["cases"], list) or not data["cases"]:
        valid.errors.append(t("cases"))
        data["cases"] = []
    for index, item in enumerate(data["cases"], 1):
        where = f"cases[{index}]"
        if not valid.fields(item, ("id", "fixture", "prompt", "contract"), (), where):
            continue
        if not valid.need(liftprobe.label(item["id"]), f"{where} > id", "label") or item["id"] in seen:
            valid.errors.append(t("cases"))
            continue
        seen.add(item["id"])
        valid.need(isinstance(item["prompt"], str) and item["prompt"].strip(), f"{where} > prompt", "label")
        fixture = folder(f"{where} > fixture", item["fixture"])
        file = base / str(item["contract"])
        if not file.is_file():
            valid.errors.append(t("missing", where=f"{where} > contract", kind="file",
                                  name=liftprobe.shown(str(item["contract"]))))
            continue
        contract = gate.check_contract(liftprobe.load(str(file)))
        automatic = [need["id"] for need in contract["requirements"] if "run" in need]
        if not automatic:
            valid.errors.append(t("no_auto", where=where))
        cases.append({"id": item["id"], "prompt": item["prompt"], "fixture": fixture,
                      "contract": contract, "home": file.resolve().parent, "checks": [*automatic, "scope"]})
    valid.finish()
    return data, arms, overlays, cases, trials


def blank_results(data, arms, cases, trials):
    agent = data["agent"]
    return {
        "version": 1,
        "setup": {"model": agent["model"], "environment": agent["environment"],
                  "budget": f"{agent.get('timeout', 600)}s per run"},
        **{arm: {"variant": data[arm]["variant"]} for arm in arms},
        "cases": [{"id": case["id"], "checks": dict.fromkeys(case["checks"], True),
                   **{arm: [dict.fromkeys(case["checks"]) for _ in range(trials)] for arm in arms}}
                  for case in cases],
    }


def commit(work):
    """A clean starting commit, independent of the user's git settings."""
    quiet = ["git", "-C", str(work), "-c", "user.name=liftprobe", "-c", "user.email=liftprobe@localhost",
             "-c", "commit.gpgsign=false", "-c", f"core.hooksPath={os.devnull}"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "--allow-empty", "-m", "start"]):
        subprocess.run([*quiet, *args], check=True, capture_output=True)
    return gate.revision(work, "HEAD")


def attempt(data, case, overlay, keep=None):
    """One agent run in a throwaway copy. Returns (observations, note, output tail)."""
    agent = data["agent"]
    with tempfile.TemporaryDirectory(prefix="liftprobe-") as temp:
        work = Path(temp) / "work"
        shutil.copytree(case["fixture"], work, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        if overlay:
            shutil.copytree(overlay, work, symlinks=True, dirs_exist_ok=True)
        base = commit(work)
        command = [part.replace("{prompt}", case["prompt"]) for part in agent["command"]]
        stdin = None if command != agent["command"] else case["prompt"]
        try:
            code, tail = gate.execute(command, work, agent.get("timeout", 600), stdin=stdin)
        except OSError as exc:
            raise Invalid(t("launch", why=exc.strerror)) from None
        if code is None:  # Running out of time is a failure of the arm, not missing data.
            result = dict.fromkeys(case["checks"], False), "timeout", tail
        elif code:
            result = dict.fromkeys(case["checks"]), "error", tail
        else:
            try:
                changed = gate.changed_since(work, base, {})
                judged = gate.judge(work, case["contract"], changed,
                                    env={"LIFTPROBE_CASE_DIR": str(case["home"])})
            except liftprobe.Invalid:  # The agent destroyed the repository.
                result = dict.fromkeys(case["checks"], False), "done", tail
            else:
                values = {item["id"]: item["status"] == "pass"
                          for item in judged["requirements"] if item["status"] != "manual"}
                values["scope"] = not (judged["outside"] or judged["protected"])
                result = values, "done", tail
        if keep:
            shutil.copytree(work, keep, symlinks=True, dirs_exist_ok=True)
            (keep.parent / (keep.name + ".log")).write_text("\n".join(tail) + "\n", encoding="utf-8")
    return result


def save(path, results):
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def run(data, arms, overlays, cases, trials, out, keep):
    results = blank_results(data, arms, cases, trials)
    total, done, errors = len(cases) * len(arms) * trials, 0, 0
    save(out, results)
    for number in range(trials):
        order = arms if number % 2 == 0 else arms[::-1]  # Alternate so that drift hits both arms.
        for index, case in enumerate(cases):
            for arm in order:
                done += 1
                saved = keep and Path(keep) / f"{index + 1}-{arm}-{number + 1}"
                values, note, tail = attempt(data, case, overlays[arm], saved and saved.resolve())
                results["cases"][index][arm][number] = values
                save(out, results)  # An interrupted run keeps what was already paid for.
                errors = errors + 1 if note == "error" else 0
                if errors >= 2:
                    raise Invalid(t("broken", tail="\n".join(tail)))
                failed = [name for name, value in values.items() if value is False]
                status = (t(note) if note != "done" else
                          t("failed", names=", ".join(failed)) if failed else t("passed"))
                print(f"[{done}/{total}] {case['id']} {'AB'[arms.index(arm)]}#{number + 1}: {status}",
                      file=sys.stderr, flush=True)
    return results


TEMPLATE = {
    "version": 1,
    "agent": {"command": ["claude", "-p", "--permission-mode", "acceptEdits", "--model", "MODEL"],
              "model": "MODEL", "environment": "this machine", "timeout": 600},
    "trials": 5,
    "baseline": {"variant": "current skill", "overlay": "variants/current"},
    "candidate": {"variant": "what changed", "overlay": "variants/new"},
    "cases": [{"id": "case-1", "fixture": "cases/case-1/repo", "prompt": "The request, as a user would write it",
               "contract": "cases/case-1/contract.json"}],
}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="The agent and the contract's commands run with your permissions in a temporary copy.\n"
               "A copy is not a sandbox: use a container for code you do not trust.\n"
               "Codex: \"command\": [\"codex\", \"exec\", \"--sandbox\", \"workspace-write\", \"-m\", MODEL, \"-\"]")
    parser.add_argument("suite", nargs="?", help="suite JSON file")
    parser.add_argument("--init", action="store_true", help="print a blank suite")
    parser.add_argument("--out", metavar="FILE", help="where to write the scorer input (required to run)")
    parser.add_argument("--keep", metavar="DIR", help="keep each workspace and the agent's last output")
    parser.add_argument("--dry-run", action="store_true", help="check the suite and count the runs")
    parser.add_argument("--lang", choices=("auto", "en", "ja"), default="auto")
    args = parser.parse_args()
    locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key)), "")
    liftprobe.LANG = int(args.lang == "ja" or (args.lang == "auto" and locale.startswith("ja")))
    sys.stdout.reconfigure(errors="backslashreplace",
                           encoding=None if sys.stdout.isatty() else "utf-8")
    if args.init:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    if not args.suite or not (args.out or args.dry_run):
        parser.error("give a suite file and --out FILE (or --dry-run)")
    try:
        data, arms, overlays, cases, trials = load_suite(args.suite)
        print(t("plan", runs=len(cases) * len(arms) * trials, cases=len(cases), arms=len(arms), trials=trials),
              file=sys.stderr)
        manual = [f"{case['id']}/{item['id']}" for case in cases
                  for item in case["contract"]["requirements"] if "run" not in item]
        if manual:
            print(t("manual", names=", ".join(manual)), file=sys.stderr)
        if args.dry_run:
            return 0
        if "MODEL" in (data["agent"]["model"], *data["agent"]["command"]):
            raise Invalid(t("placeholder"))
        out = Path(args.out)
        if out.exists():
            raise Invalid(t("exists", name=liftprobe.shown(args.out)))
        results = run(data, arms, overlays, cases, trials, out, args.keep)
    except liftprobe.Invalid as exc:
        print(exc, file=sys.stderr)
        return 2
    print(liftprobe.report(liftprobe.evaluate(results)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
