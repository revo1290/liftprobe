"""The gate and the trial runner, driven through their command lines."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/liftprobe/scripts"
ENV = {**os.environ, "LC_ALL": "C.UTF-8", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
PY = f'"{sys.executable}" -I'


def has(path, text):
    """A portable check command: the file contains the text."""
    return (f'"{sys.executable}" -c "import pathlib,sys; '
            f"sys.exit('{text}' not in pathlib.Path('{path}').read_text())\"")


def contract(**extra):
    return {"requirements": [
        {"id": "comma", "text": "Accept commas", "run": has("src/price.py", "comma")},
        {"id": "yen", "text": "Accept the yen sign", "run": has("src/price.py", "yen")}],
        "allow": ["src/price.py"], "protect": ["tests/**"], **extra}


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")


def call(script, *args, cwd, stdin=""):
    return subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *args], cwd=cwd, input=stdin,
                          capture_output=True, text=True, encoding="utf-8", timeout=60, env=ENV)


class Repository(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        write(self.root, "src/price.py", "pass\n")
        write(self.root, "tests/test_price.py", "original\n")
        write(self.root, ".liftprobe/contract.json", contract())
        self.git("init", "-q")
        self.commit()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True, env=ENV)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "x")

    def gate(self, *args, stdin=""):
        return call("gate.py", *args, cwd=self.root, stdin=stdin)

    def judged(self, *args):
        return json.loads(self.gate("--json", *args).stdout)

    def solve(self, text="comma yen\n"):
        write(self.root, "src/price.py", text)


class Gate(Repository):
    def test_a_dropped_requirement_fails(self):
        self.solve("comma\n")
        result = self.gate()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[NOT MET] yen", result.stdout)
        self.solve()
        self.assertEqual(self.gate().returncode, 0)

    def test_unrequested_changes_fail_even_when_every_check_passes(self):
        self.solve()
        write(self.root, "tests/test_price.py", "weakened\n")
        write(self.root, "src/extra.py", "new\n")
        result = self.judged()
        self.assertFalse(result["passed"])
        self.assertEqual(result["protected"], ["tests/test_price.py"])
        self.assertEqual(result["outside"], ["src/extra.py"])

    def test_deleting_and_renaming_are_changes(self):
        self.solve()
        (self.root / "tests/test_price.py").rename(self.root / "src/old.py")
        result = self.judged()
        self.assertEqual(result["protected"], ["tests/test_price.py"])
        self.assertEqual(result["outside"], ["src/old.py"])

    def test_committing_does_not_hide_a_change_after_start(self):
        self.assertEqual(self.gate("--start").returncode, 0)
        self.solve()
        write(self.root, "tests/test_price.py", "weakened\n")
        self.commit()
        self.assertEqual(self.judged()["protected"], ["tests/test_price.py"])
        # Without a record, the same commit is invisible unless CI names the base.
        self.gate("--end")
        self.assertEqual(self.judged()["protected"], [])
        self.assertEqual(self.judged("--base", "HEAD~1")["protected"], ["tests/test_price.py"])

    def test_base_without_the_contract_fails_before_running_anything(self):
        (self.root / ".liftprobe/contract.json").unlink()
        self.commit()
        marker = f'"{sys.executable}" -c "open(\'ran\', \'w\')"'
        write(self.root, ".liftprobe/contract.json",
              {"requirements": [{"id": "branch", "text": "From the branch", "run": marker}]})
        for committed in (False, True):
            if committed:
                self.commit()
            result = self.gate("--base", "HEAD~1" if committed else "HEAD")
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertIn(".liftprobe/contract.json is not in", result.stderr)
            self.assertFalse((self.root / "ran").exists())

    def test_an_empty_base_is_an_unknown_revision(self):
        self.solve()
        result = self.gate("--base", "")
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn("Unknown git revision", result.stderr)

    def test_work_already_uncommitted_is_left_alone_unless_touched(self):
        write(self.root, "notes.txt", "my draft\n")
        write(self.root, "tests/test_price.py", "my edit\n")
        self.gate("--start")
        self.solve()
        self.assertEqual(self.gate().returncode, 0)
        write(self.root, "tests/test_price.py", "original\n")  # Reverting the user's edit.
        (self.root / "notes.txt").unlink()
        result = self.judged()
        self.assertEqual((result["protected"], result["outside"]), (["tests/test_price.py"], ["notes.txt"]))

    def test_rewriting_the_contract_does_not_help(self):
        for start in (False, True):
            with self.subTest(start=start):
                write(self.root, ".liftprobe/contract.json", contract())
                if start:
                    self.gate("--start")
                easy = contract()
                easy["requirements"] = easy["requirements"][:1]
                write(self.root, ".liftprobe/contract.json", easy)
                self.solve("comma\n")
                result = self.judged()
                self.assertTrue(result["tampered"])
                self.assertEqual([item["status"] for item in result["requirements"]], ["pass", "fail"])
        write(self.root, ".liftprobe/contract.json", "{broken")
        self.assertTrue(self.judged()["tampered"])
        self.assertEqual(self.gate("--hook", "--lang", "en").returncode, 2)

    def test_manual_requirements_are_listed_not_passed_over(self):
        data = contract()
        data["requirements"].append({"id": "tone", "text": "Reads politely", "manual": True})
        write(self.root, ".liftprobe/contract.json", data)
        self.commit()
        self.solve()
        output = self.gate().stdout
        self.assertIn("NOT CHECKED", output)
        self.assertIn("1 requirement(s) still need a person", output)

    def test_stop_hook_blocks_until_nothing_changes(self):
        self.gate("--start")
        first = self.gate("--hook", stdin='{"stop_hook_active": false}')
        self.assertEqual(first.returncode, 2)
        self.assertIn("yen", first.stderr)
        self.assertEqual(first.stdout, "")
        self.solve("comma\n")  # Progress: block again with the new list.
        self.assertEqual(self.gate("--hook", stdin='{"stop_hook_active": true}').returncode, 2)
        self.assertEqual(self.gate("--hook", stdin='{"stop_hook_active": true}').returncode, 0)
        self.solve()
        self.assertEqual(self.gate("--hook").returncode, 0)

    def test_stop_hook_ignores_projects_without_a_contract(self):
        (self.root / ".liftprobe/contract.json").unlink()
        self.assertEqual(self.gate("--hook").returncode, 0)

    def test_invalid_contracts_are_explained(self):
        for bad in ({}, {"requirements": []}, {"requirements": [{"id": "a", "text": "b"}]},
                    {"requirements": [{"id": "scope", "text": "b", "manual": True}]},
                    {**contract(), "alow": []}, {**contract(), "allow": "src"}):
            write(self.root, ".liftprobe/contract.json", bad)
            self.git("add", "-A")
            self.git("commit", "-qm", "x", "--allow-empty")
            result = self.gate()
            self.assertEqual(result.returncode, 2, bad)
            self.assertNotIn("Traceback", result.stderr)

    def test_init_prints_a_contract_the_gate_accepts(self):
        write(self.root, ".liftprobe/contract.json", self.gate("--init").stdout)
        self.assertEqual(self.gate("--start").returncode, 0)


AGENT = """
import pathlib, sys
prompt = sys.stdin.read()
price = pathlib.Path("src/price.py")
if pathlib.Path("RULES.md").exists():
    price.write_text("comma yen\\n")
else:
    price.write_text("comma\\n")
    pathlib.Path("tests/test_price.py").write_text("weakened\\n")
"""


class Trial(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        write(self.root, "agent.py", AGENT)
        write(self.root, "repo/src/price.py", "pass\n")
        write(self.root, "repo/tests/test_price.py", "original\n")
        write(self.root, "new/RULES.md", "Keep every requirement.\n")
        write(self.root, "contract.json", contract())
        self.suite = {
            "agent": {"command": [sys.executable, "-I", str(self.root / "agent.py")], "model": "fake@1",
                      "environment": "test", "timeout": 30},
            "trials": 3,
            "baseline": {"variant": "no rules"},
            "candidate": {"variant": "rules file", "overlay": "new"},
            "cases": [{"id": "price", "fixture": "repo", "prompt": "Accept commas and yen",
                       "contract": "contract.json"}]}

    def trial(self, *args):
        write(self.root, "suite.json", self.suite)
        return call("trial.py", "suite.json", *args, cwd=self.root)

    def results(self):
        return json.loads((self.root / "out.json").read_text(encoding="utf-8"))

    def test_a_change_that_keeps_requirements_is_measured_as_better(self):
        output = self.trial("--out", "out.json", "--lang", "en", "--keep", "kept")
        self.assertEqual(output.returncode, 0, output.stderr)
        case = self.results()["cases"][0]
        self.assertEqual(case["baseline"], [{"comma": True, "yen": False, "scope": False}] * 3)
        self.assertEqual(case["candidate"], [{"comma": True, "yen": True, "scope": True}] * 3)
        self.assertIn("B - A: +100 points", output.stdout)
        self.assertEqual((self.root / "kept/1-baseline-1/tests/test_price.py").read_text(), "weakened\n")
        self.assertEqual((self.root / "repo/tests/test_price.py").read_text(), "original\n")

    def test_dry_run_counts_without_running(self):
        self.suite["agent"]["command"] = ["no-such-agent"]
        output = self.trial("--dry-run", "--lang", "en")
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("6 agent run(s)", output.stderr)

    def test_agent_errors_are_unknown_and_stop_the_run(self):
        self.suite["agent"]["command"] = [sys.executable, "-c", "raise SystemExit('no login')"]
        output = self.trial("--out", "out.json", "--lang", "en")
        self.assertEqual(output.returncode, 2)
        self.assertIn("no login", output.stderr)
        self.assertEqual(self.results()["cases"][0]["baseline"][0], {"comma": None, "yen": None, "scope": None})

    def test_running_out_of_time_is_a_failure(self):
        self.suite["agent"].update(command=[sys.executable, "-c", "import time; time.sleep(20)"], timeout=0.2)
        self.suite["trials"] = 1
        del self.suite["candidate"]
        self.assertEqual(self.trial("--out", "out.json").returncode, 0)
        self.assertEqual(self.results()["cases"][0]["baseline"][0], {"comma": False, "yen": False, "scope": False})

    def test_bad_suites_and_existing_output_are_refused(self):
        write(self.root, "out.json", "keep me")
        self.assertEqual(self.trial("--out", "out.json").returncode, 2)
        self.assertEqual((self.root / "out.json").read_text(), "keep me")
        for change in ({"trials": 0}, {"baseline": {"variant": "a", "overlay": "nowhere"}},
                       {"cases": []}, {"agent": {"command": "claude"}}):
            suite, self.suite = self.suite, {**self.suite, **change}
            output = self.trial("--dry-run")
            self.assertEqual(output.returncode, 2, change)
            self.assertNotIn("Traceback", output.stderr)
            self.suite = suite

    def test_hidden_checks_live_outside_the_workspace(self):
        write(self.root, "hidden.py", "import pathlib, sys\nsys.exit('yen' not in pathlib.Path('src/price.py').read_text())\n")
        data = contract()
        data["requirements"] = [{"id": "hidden", "text": "Held out",
                                 "run": f'{PY} -c "import os,runpy; runpy.run_path(os.environ[\'LIFTPROBE_CASE_DIR\']+\'/hidden.py\')"'}]
        write(self.root, "contract.json", data)
        self.assertEqual(self.trial("--out", "out.json").returncode, 0)
        case = self.results()["cases"][0]
        self.assertEqual([run["hidden"] for run in case["candidate"]], [True] * 3)
        self.assertEqual([run["hidden"] for run in case["baseline"]], [False] * 3)

    def test_the_shipped_example_is_a_valid_suite(self):
        suite = ROOT / "examples/trial/suite.json"
        output = call("trial.py", str(suite), "--dry-run", "--lang", "en", cwd=self.root)
        self.assertEqual(output.returncode, 0, output.stderr)
        self.assertIn("10 agent run(s)", output.stderr)
        output = call("trial.py", str(suite), "--out", "out.json", "--lang", "en", cwd=self.root)
        self.assertEqual(output.returncode, 2)
        self.assertIn("Replace MODEL", output.stderr)


if __name__ == "__main__":
    unittest.main()
