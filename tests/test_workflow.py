import unittest
from pathlib import Path
try:
    import yaml
except Exception:
    yaml = None

class T(unittest.TestCase):
    @unittest.skipIf(yaml is None, "PyYAML not installed")
    def test_workflows_are_valid_yaml(self):
        for f in (Path(__file__).resolve().parent.parent / ".github/workflows").glob("*.yml"):
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
            self.assertIn("jobs", data, f.name)
            for job in data["jobs"].values():
                for step in job["steps"]:
                    self.assertTrue("uses" in step or "run" in step, f"{f.name}: step without uses/run: {step}")

if __name__ == "__main__":
    unittest.main()
