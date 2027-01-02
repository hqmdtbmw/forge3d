"""Registry contract tests. Passing these is not a FORGE proof."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from forge.challenge_registry import DEFAULT, load_registry, validate_registry


class ChallengeRegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry()

    def clone(self):
        return copy.deepcopy(self.registry)

    def test_current_registry(self):
        self.assertEqual(validate_registry(self.registry), [])
        self.assertGreater(len(self.registry["challenges"]), 100)
        self.assertEqual(self.registry["proof_state"],
                         {"physical_timed_instant": "FAIL", "realism": "FAIL"})

    def test_exactly_one_hundred_is_rejected(self):
        data = self.clone()
        data["challenges"] = data["challenges"][:100]
        self.assertTrue(any("more than 100" in e for e in validate_registry(data)))

    def test_duplicate_id_is_rejected(self):
        data = self.clone()
        data["challenges"][1]["id"] = data["challenges"][0]["id"]
        self.assertTrue(any("duplicate id" in e for e in validate_registry(data)))

    def test_duplicate_title_with_punctuation_is_rejected(self):
        data = self.clone()
        data["challenges"][1]["challenge"] = data["challenges"][0]["challenge"].upper() + "!"
        self.assertTrue(any("duplicate challenge" in e for e in validate_registry(data)))

    def test_duplicate_gate_metric_is_rejected(self):
        data = self.clone()
        data["challenges"][1]["gate"]["metric"] = data["challenges"][0]["gate"]["metric"]
        self.assertTrue(any("duplicate gate metric" in e for e in validate_registry(data)))

    def test_missing_evidence_and_invalid_gate_are_rejected(self):
        data = self.clone()
        data["challenges"][0]["evidence_required"] = ["one artifact"]
        data["challenges"][1]["gate"]["threshold"] = float("nan")
        data["challenges"][2]["gate"]["operator"] = "approximately"
        errors = validate_registry(data)
        self.assertTrue(any("evidence artifacts" in e for e in errors))
        self.assertTrue(any("threshold" in e for e in errors))
        self.assertTrue(any("operator" in e for e in errors))

    def test_no_paper_physical_pass(self):
        data = self.clone()
        data["proof_state"]["physical_timed_instant"] = "PASS"
        self.assertTrue(any("must remain FAIL" in e for e in validate_registry(data)))
        data = self.clone()
        data["challenges"][0]["status"] = "verified"
        self.assertTrue(any("unsupported status" in e for e in validate_registry(data)))

    def test_duplicate_json_keys_and_cli_exit_status(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "bad.json"
            path.write_text('{"schema":"x","schema":"y"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate JSON"):
                load_registry(path)
            result = subprocess.run([sys.executable, "-m", "forge.challenge_registry", str(path)],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(json.loads(result.stderr)["valid"])
            path.write_text(json.dumps({**self.registry, "challenges": []}), encoding="utf-8")
            result = subprocess.run([sys.executable, "-m", "forge.challenge_registry", str(path)],
                                    capture_output=True, text=True, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("more than 100", result.stderr)

    def test_cli_reports_actual_count(self):
        result = subprocess.run([sys.executable, "-m", "forge.challenge_registry", str(DEFAULT)],
                                capture_output=True, text=True, check=True)
        report = json.loads(result.stdout)
        self.assertEqual(report["count"], len(self.registry["challenges"]))
        self.assertTrue(report["valid"])


if __name__ == "__main__":
    unittest.main()
