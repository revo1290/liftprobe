"""Public packaging and documented example checks."""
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

    def test_local_documentation_links_exist(self):
        for document in ROOT.rglob("*.md"):
            for url in re.findall(r"\]\(([^()]+)\)", document.read_text(encoding="utf-8")):
                if url.startswith(("https://", "#")):
                    continue
                self.assertTrue((document.parent / url.split("#")[0]).exists(), f"{document}: {url}")

    def test_measurement_example_works(self):
        guide = (SKILL / "references/measurement.md").read_text(encoding="utf-8")
        raw = guide.split("```json\n")[1].split("\n```")[0]
        result = subprocess.run([sys.executable, "-I", str(SKILL / "scripts/liftprobe.py"),
                                 "-", "--json"], input=raw, capture_output=True, text=True,
                                check=True, timeout=10)
        self.assertEqual(json.loads(result.stdout)["comparison"]["improved"], ["export"])


if __name__ == "__main__":
    unittest.main()
