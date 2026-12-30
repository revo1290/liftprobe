"""Public packaging and documented example checks."""
import ast
import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/liftprobe"


class Release(unittest.TestCase):
    def test_portable_skill_metadata(self):
        contents = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        _, metadata, body = contents.split("---", 2)
        name, description = metadata.strip().splitlines()
        self.assertEqual(name, "name: " + SKILL.name)
        self.assertTrue(description.startswith("description: "))
        self.assertTrue(1 <= len(description[13:]) <= 1024)
        self.assertIn("liftprobe.py", body)
        self.assertIn("$liftprobe", (SKILL / "agents/openai.yaml").read_text(encoding="utf-8"))

    def test_plugin_files_match_the_skill_and_changelog(self):
        plugin, market = (json.loads((ROOT / f".claude-plugin/{name}.json").read_text(encoding="utf-8"))
                          for name in ("plugin", "marketplace"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(plugin["version"], re.search(r"^## (\d+\.\d+\.\d+)$", changelog, re.M)[1])
        entry, = market["plugins"]
        self.assertEqual({plugin["name"], entry["name"], market["name"]}, {SKILL.name})
        self.assertEqual(entry["source"], "./")
        self.assertNotIn("version", entry)

    def test_local_documentation_links_exist(self):
        for document in ROOT.rglob("*.md"):
            for url in re.findall(r"\]\(([^()]+)\)", document.read_text(encoding="utf-8")):
                if url.startswith(("https://", "#")):
                    continue
                self.assertTrue((document.parent / url.split("#")[0]).exists(), f"{document}: {url}")

    def score(self, *args, **kwargs):
        return subprocess.run([sys.executable, "-I", str(SKILL / "scripts/liftprobe.py"), *args],
                              capture_output=True, text=True, encoding="utf-8", check=True,
                              timeout=10, **kwargs).stdout

    def test_json_examples_in_the_guides_work(self):
        for name, expected in (("measurement", "export"), ("session", "rows")):
            guide = (SKILL / f"references/{name}.md").read_text(encoding="utf-8")
            raw = guide.split("```json\n")[1].split("\n```")[0]
            result = json.loads(self.score("-", "--json", input=raw))
            found = result["comparison"]["improved"] if name == "measurement" else \
                result["transitions"]["regressed"]
            self.assertEqual(found, [expected])

    def test_readme_shows_the_real_output(self):
        for name, lang in (("README.md", "en"), ("README.ja.md", "ja")):
            shown = (ROOT / name).read_text(encoding="utf-8").split("```text\n")[1].split("```")[0]
            self.assertEqual(shown, self.score(str(ROOT / "examples/api.json"), "--lang", lang))

    def test_message_keys_are_unique(self):
        tree = ast.parse((SKILL / "scripts/liftprobe.py").read_text(encoding="utf-8"))
        table = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                     and node.targets[0].id == "TEXT")
        keys = [key.value for key in table.keys]
        self.assertCountEqual(keys, set(keys))

    def test_every_message_has_the_same_placeholders_in_both_languages(self):
        source = "import sys, json; sys.path.insert(0, sys.argv[1]); sys.dont_write_bytecode = True; " \
                 "import liftprobe; print(json.dumps(liftprobe.TEXT))"
        output = subprocess.run([sys.executable, "-c", source, str(SKILL / "scripts")],
                                capture_output=True, text=True, check=True, timeout=10).stdout
        for key, (english, japanese) in json.loads(output).items():
            fields = [sorted(re.findall(r"\{(\w+)\}", text)) for text in (english, japanese)]
            self.assertEqual(*fields, key)


if __name__ == "__main__":
    unittest.main()
