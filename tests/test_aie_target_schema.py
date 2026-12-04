import copy
import json
import unittest
from pathlib import Path

try:
    from jsonschema import Draft202012Validator
except ImportError:  # Installed by the dedicated AIE schema workflow.
    Draft202012Validator = None

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "schemas" / "agnostic-incus-target.schema.json").read_text())
FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "kde-neon-user-noble-target.json").read_text())


class TargetSchemaTests(unittest.TestCase):
    @unittest.skipIf(Draft202012Validator is None, "jsonschema is installed by the dedicated AIE schema workflow")
    def setUp(self):
        Draft202012Validator.check_schema(SCHEMA)
        self.validator = Draft202012Validator(SCHEMA)

    def test_kde_neon_target_fixture_is_valid(self):
        self.assertEqual(list(self.validator.iter_errors(FIXTURE)), [])

    def test_rejects_untrusted_endpoint_field(self):
        target = copy.deepcopy(FIXTURE)
        target["incus_endpoint"] = "production"
        self.assertTrue(list(self.validator.iter_errors(target)))

    def test_rejects_mutable_source_reference(self):
        target = copy.deepcopy(FIXTURE)
        target["provenance"]["source_commit"] = "main"
        self.assertTrue(list(self.validator.iter_errors(target)))

    def test_rejects_unbounded_resource_request(self):
        target = copy.deepcopy(FIXTURE)
        target["resources"]["cpu"] = 0
        self.assertTrue(list(self.validator.iter_errors(target)))


if __name__ == "__main__":
    unittest.main()
