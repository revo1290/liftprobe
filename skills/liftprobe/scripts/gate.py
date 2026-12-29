#!/usr/bin/env python3
"""Fail a task that drops a requirement or changes what it was not asked to. Python 3.10+, git."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I leaves the script's directory out.
import liftprobe  # noqa: E402

CONTRACT = ".liftprobe/contract.json"
IGNORE = ("**/__pycache__/**", "**/*.pyc")
PROTECT = (".liftprobe/**",)  # Check scripts must not be rewritten by the task they judge.
TIMEOUT = 300

TEXT = {
    "git": ("Run this inside a git repository", "gitリポジトリの中で実行してください"),
    "base": ("Unknown git revision: {name}", "gitのリビジョンが見つかりません: {name}"),
    "requirements": ("requirements must be a nonempty list", "requirementsは1件以上のリストにしてください"),
    "one_of": ('needs either "run": "command" or "manual": true',
               '"run": "コマンド" か "manual": true のどちらか一方が必要です'),
    "reserved": ('"scope" is reserved. Use another id', '"scope"は予約語です。別のidにしてください'),
    "patterns": ("must be a list of path patterns", "パスのパターンのリストにしてください"),
    "no_contract": ("No contract at {name}. Create one with --init", "{name} がありません。--initで作れます"),
    "started": ("Recorded the start: {n} requirement(s). Run the same command without --start when done.",
                "開始時点を記録しました（要件{n}件）。作業後に--startなしで実行してください。"),
    "uncommitted": ("The contract is not in the starting commit, so the task could have written it. "
                    "Commit it or run --start before the next task.",
                    "契約が開始時点のコミットにないため、作業中に書かれた可能性があります。"
                    "次は作業前にコミットするか--startを実行してください。"),
    "not_in_base": ("{name} is not in {base}, so the branch could have written it. Commit it to the base first.",
                    "{name} が {base} にありません。ブランチ側で書けるため判定しません。先にbaseへコミットしてください。"),
    "tampered": ("The contract changed since the task began (if you changed it, run --start again)",
                 "作業開始後に契約が変わっています（自分で変えた場合は--startをやり直してください）"),
    "ended": ("Removed the record of the start.", "開始時点の記録を消しました。"),
    "pass": ("met", "達成"), "fail": ("NOT MET", "未達"), "manual": ("NOT CHECKED (manual)", "未確認（手動）"),
    "outside": ("Changed outside the allowed paths", "許可していない場所の変更"),
    "protected": ("Changed protected files", "保護対象の変更"),
    "ok": ("Passed: every automatic check, and no unwanted change.",
           "合格: 自動チェックはすべて達成。余計な変更もありません。"),
    "bad": ("Failed: {failed} requirement(s) not met, {changes} unwanted change(s).",
            "不合格: 未達の要件{failed}件、余計な変更{changes}件。"),
    "unchecked": ("{n} requirement(s) still need a person to check them.",
                  "人の確認が必要な要件が{n}件残っています。"),
    "hook": ("The task is not done. Fix what follows, or tell the user plainly that it is not met. "
             "Do not edit the contract or protected files.",
             "作業は完了していません。次を直すか、未達であることをユーザーにはっきり伝えてください。"
             "契約と保護対象は編集しないでください。"),
}


def t(key, **values):
    return TEXT[key][liftprobe.LANG].format(**values)


class Invalid(liftprobe.Invalid):
    pass


# ------------------------------------------------------------------ contract

def check_contract(data):
    """Validate and return the contract. All problems are reported at once."""
    valid = liftprobe.Validator()
    if not valid.fields(data, ("requirements",), ("version", "allow", "protect", "ignore", "timeout"), ""):
        valid.finish()
    valid.need(data.get("version", 1) == 1, "", "version")
    errors, seen = [], set()
    items = data["requirements"]
    if not isinstance(items, list) or not items:
        errors.append(t("requirements"))
        items = []
    for index, item in enumerate(items, 1):
        where = f"requirements[{index}]"
        if not valid.fields(item, ("id", "text"), ("run", "manual"), where):
            continue
        for key in ("id", "text"):
            valid.need(liftprobe.label(item[key]), f"{where} > {key}", "label")
        if item["id"] == "scope":
            errors.append(f"{where}: {t('reserved')}")
        valid.need(item["id"] not in seen if isinstance(item["id"], str) else True, where, "duplicate_key",
                   name=liftprobe.shown(str(item["id"])))
        seen.add(str(item["id"]))
        command = item.get("run")
        if not ((isinstance(command, str) and command.strip() and "manual" not in item)
                or (item.get("manual") is True and "run" not in item)):
            errors.append(f"{where}: {t('one_of')}")
    for key in ("allow", "protect", "ignore"):
        if key in data and not (isinstance(data[key], list) and all(isinstance(p, str) and p for p in data[key])):
            errors.append(f"{key}: {t('patterns')}")
    if "timeout" in data:
        valid.need(liftprobe.number(data["timeout"]) and data["timeout"] > 0, "timeout", "number")
    valid.errors += errors
    valid.finish()
    return data


def pattern(glob):
    """** crosses directories, * and ? do not. A trailing / means everything below."""
    if glob.endswith("/"):
        glob += "**"
    out, i = "", 0
    while i < len(glob):
        if glob.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif glob.startswith("**", i):
            out, i = out + ".*", i + 2
        else:
            out += {"*": "[^/]*", "?": "[^/]"}.get(glob[i], re.escape(glob[i]))
            i += 1
    return re.compile(out + r"\Z", re.DOTALL)


def matches(path, globs):
    return any(pattern(glob).match(path) for glob in globs)


# ----------------------------------------------------------------------- git

def git(root, *args):
    done = subprocess.run(["git", "-C", str(root), "-c", "core.quotepath=off", *args], capture_output=True)
    if done.returncode:
        raise Invalid(t("git"))
    return done.stdout


def names(root, *args):
    return {os.fsdecode(name) for name in git(root, *args).split(b"\0") if name}


def repository(start="."):
    return Path(os.fsdecode(git(start, "rev-parse", "--show-toplevel").strip()))


def revision(root, name):
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "-q", name + "^{commit}"],
                          capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else None


def fingerprint(path):
    if path.is_symlink():
        return "link:" + os.readlink(path)
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def differing(root, base):
    if base is None:  # No commit yet: everything is new.
        return names(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return (names(root, "diff", "--name-only", "--no-renames", "-z", base, "--")
            | names(root, "ls-files", "-z", "--others", "--exclude-standard"))


def changed_since(root, base, dirty):
    """Files the task changed. Work already uncommitted at the start counts only if touched again."""
    return sorted(path for path in differing(root, base) | dirty.keys()
                  if path not in dirty or fingerprint(root / path) != dirty[path])


def state_path(root):
    return Path(os.fsdecode(git(root, "rev-parse", "--absolute-git-dir").strip())) / "liftprobe.json"


def read_state(root):
    try:
        return json.loads(state_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def start(root, contract):
    base = revision(root, "HEAD")
    state = {"base": base, "contract": contract,
             "dirty": {path: fingerprint(root / path) for path in differing(root, base)}}
    state_path(root).write_text(json.dumps(state), encoding="utf-8")


# ------------------------------------------------------------------- checking

def stop(process):
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    process.kill()
    process.wait()


def execute(command, cwd, timeout, env=None, stdin=None, shell=False):
    """Run to completion or kill the whole process group. Returns (exit code or None, last lines)."""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as feed:
        if stdin is not None:
            feed.write(stdin.encode("utf-8"))
            feed.seek(0)
        process = subprocess.Popen(command, cwd=cwd, shell=shell, stdout=out, stderr=subprocess.STDOUT,
                                   stdin=feed if stdin is not None else subprocess.DEVNULL,
                                   env={**os.environ, **(env or {})}, start_new_session=os.name == "posix")
        try:
            code = process.wait(timeout)
        except subprocess.TimeoutExpired:
            code = None
            stop(process)
        except BaseException:
            stop(process)
            raise
        out.seek(max(0, out.seek(0, os.SEEK_END) - 4000))
        tail = out.read().decode("utf-8", "replace").strip().splitlines()[-8:]
    return code, tail


def judge(root, contract, changed, env=None, contract_path=CONTRACT):
    """Grade every requirement and list unwanted changes. Scope is taken before any check runs."""
    ignored = (*IGNORE, *contract.get("ignore", []))
    files = [path for path in changed if path != contract_path and not matches(path, ignored)]
    protected = [path for path in files if matches(path, (*PROTECT, *contract.get("protect", [])))]
    outside = [path for path in files
               if "allow" in contract and path not in protected and not matches(path, contract["allow"])]
    results = []
    for item in contract["requirements"]:
        result = {"id": item["id"], "text": item["text"], "status": "manual", "tail": []}
        if "run" in item:
            code, tail = execute(item["run"], root, contract.get("timeout", TIMEOUT), env, shell=True)
            result["status"], result["tail"] = ("pass", []) if code == 0 else ("fail", tail)
        results.append(result)
    return {"requirements": results, "outside": outside, "protected": protected}


def check(root, contract_path=CONTRACT, base=None):
    """Judge the working tree against the contract as it stood when the task began."""
    named = base  # Given with --base. Even an empty name must not fall back to the working tree.
    state = read_state(root) if named is None else None
    current = None
    if (root / contract_path).is_file():
        try:
            current = liftprobe.load(str(root / contract_path))
        except liftprobe.Invalid:
            if not state:  # With a record, a broken file is just another way of changing it.
                raise
    warnings, tampered = [], False
    if state:
        base, dirty, contract = state["base"], state["dirty"], state["contract"]
        tampered = current != contract
    else:
        head = revision(root, "HEAD" if named is None else named)
        if named is not None and not head:
            raise Invalid(t("base", name=liftprobe.shown(named)))
        base, dirty, contract = head, {}, current
        committed = subprocess.run(["git", "-C", str(root), "show", f"{base}:{contract_path}"],
                                   capture_output=True) if base else None
        if committed and committed.returncode == 0:
            try:
                contract = json.loads(committed.stdout.decode("utf-8-sig"))
            except ValueError:
                raise Invalid(t("no_contract", name=contract_path)) from None
            tampered = current != contract
        elif named is not None:
            raise Invalid(t("not_in_base", name=contract_path, base=liftprobe.shown(named)))
        elif contract is not None:
            warnings.append(t("uncommitted"))
    if contract is None:
        raise Invalid(t("no_contract", name=contract_path))
    check_contract(contract)
    result = judge(root, contract, changed_since(root, base, dirty), contract_path=contract_path)
    failed = sum(item["status"] == "fail" for item in result["requirements"])
    changes = len(result["outside"]) + len(result["protected"]) + tampered
    return {**result, "tampered": tampered, "passed": not (failed or changes),
            "failed": failed, "changes": changes, "warnings": warnings}


def report(result):
    lines = [t("ok") if result["passed"] else t("bad", failed=result["failed"], changes=result["changes"])]
    for item in result["requirements"]:
        lines.append(f"  [{t(item['status'])}] {item['id']}: {item['text']}")
        lines += [f"      | {line}" for line in item["tail"]]
    if result["tampered"]:
        lines.append("  " + t("tampered"))
    for key in ("protected", "outside"):
        if result[key]:
            lines.append(f"  {t(key)}: " + ", ".join(map(liftprobe.shown, result[key][:20]))
                         + (f" (+{len(result[key]) - 20})" if len(result[key]) > 20 else ""))
    manual = sum(item["status"] == "manual" for item in result["requirements"])
    if manual:
        lines.append(t("unchecked", n=manual))
    return "\n".join(lines + result["warnings"])


def hook(root, contract_path, again):
    """Stop hook: exit 2 sends stderr back to the agent. The same failure twice lets it stop."""
    state = read_state(root)
    if not state and not (root / contract_path).is_file():
        return 0
    result = check(root, contract_path)
    if result["passed"]:
        return 0
    failure = [[item["id"] for item in result["requirements"] if item["status"] == "fail"],
               result["protected"], result["outside"], result["tampered"]]
    if state:
        if again and state.get("blocked") == failure:
            return 0  # No progress: blocking again would only loop.
        state_path(root).write_text(json.dumps({**state, "blocked": failure}), encoding="utf-8")
    elif again:
        return 0
    print(t("hook") + "\n" + report(result), file=sys.stderr)
    return 2


TEMPLATE = {
    "version": 1,
    "requirements": [
        {"id": "example", "text": "One condition from the request", "run": "python3 -m pytest -q"},
        {"id": "by-eye", "text": "A condition only a person can judge", "manual": True},
    ],
    "allow": ["src/**"],
    "protect": ["tests/**"],
}


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="exit codes: 0 passed, 1 failed, 2 invalid input (with --hook: 2 blocks the stop)\n"
               "The contract's commands run in a shell. Only use a contract you have read.")
    parser.add_argument("contract", nargs="?", default=CONTRACT, help=f"default: {CONTRACT}")
    parser.add_argument("--init", action="store_true", help="print a blank contract")
    parser.add_argument("--start", action="store_true", help="record the state before the task begins")
    parser.add_argument("--end", action="store_true", help="forget the recorded start when the task is over")
    parser.add_argument("--base", metavar="REV",
                        help="compare with this commit, which must hold the contract, for CI")
    parser.add_argument("--hook", action="store_true", help="act as an agent's stop hook")
    parser.add_argument("--json", action="store_true", help="print structured results")
    parser.add_argument("--lang", choices=("auto", "en", "ja"), default="auto")
    args = parser.parse_args()
    locale = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key)), "")
    liftprobe.LANG = int(args.lang == "ja" or (args.lang == "auto" and locale.startswith("ja")))
    sys.stdout.reconfigure(errors="backslashreplace",
                           encoding=None if sys.stdout.isatty() else "utf-8")
    if args.init:
        print(json.dumps(TEMPLATE, indent=2))
        return 0
    again = False
    if args.hook and not sys.stdin.isatty():
        try:
            again = json.load(sys.stdin).get("stop_hook_active") is True
        except (ValueError, AttributeError):
            pass
    try:
        root = repository()
        path = Path(args.contract)
        contract_path = (path if args.contract == CONTRACT else path.resolve().relative_to(root)).as_posix()
        if args.hook:
            return hook(root, contract_path, again)
        if args.end:
            state_path(root).unlink(missing_ok=True)
            print(t("ended"))
            return 0
        if args.start:
            if not (root / contract_path).is_file():
                raise Invalid(t("no_contract", name=contract_path))
            contract = check_contract(liftprobe.load(str(root / contract_path)))
            start(root, contract)
            print(t("started", n=len(contract["requirements"])))
            return 0
        result = check(root, contract_path, args.base)
    except (liftprobe.Invalid, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1 if args.hook else 2  # A broken contract must not trap the agent in a loop.
    print(json.dumps(result, indent=2, ensure_ascii=False) if args.json else report(result))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
