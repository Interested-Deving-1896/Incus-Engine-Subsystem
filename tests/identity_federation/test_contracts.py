import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "schemas" / "identity-federation" / "v1"
FIXTURES = ROOT / "examples" / "identity-federation" / "v1"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


class IdentityFederationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.principal_schema = load_json(SCHEMAS / "principal.schema.json")
        cls.request_schema = load_json(SCHEMAS / "reconcile-request.schema.json")
        Draft202012Validator.check_schema(cls.principal_schema)
        Draft202012Validator.check_schema(cls.request_schema)
        cls.principal_validator = Draft202012Validator(
            cls.principal_schema, format_checker=FormatChecker()
        )
        cls.request_validator = Draft202012Validator(
            cls.request_schema, format_checker=FormatChecker()
        )

    def test_cross_platform_principal_fixture(self):
        self.principal_validator.validate(
            load_json(FIXTURES / "principal-linux-windows.json")
        )

    def test_read_only_reconciliation_fixture(self):
        self.request_validator.validate(
            load_json(FIXTURES / "reconcile-inspect.json")
        )

    def test_principal_rejects_secret_fields(self):
        principal = load_json(FIXTURES / "principal-linux-windows.json")
        principal["credentials"] = {"passwordHash": "must-never-be-present"}
        self.assertTrue(list(self.principal_validator.iter_errors(principal)))

    def test_reconcile_requires_approval_and_explicit_write_intent(self):
        request = load_json(FIXTURES / "reconcile-inspect.json")
        request.update({"mode": "reconcile", "dryRun": False})
        errors = list(self.request_validator.iter_errors(request))
        self.assertTrue(errors)

        request["approvalRef"] = "approval:explicit-fixture"
        self.request_validator.validate(request)

    def test_guest_to_authority_is_proposal_only(self):
        request = load_json(FIXTURES / "reconcile-inspect.json")
        request.update({
            "direction": "target-to-authority-proposal",
            "mode": "reconcile",
            "dryRun": False,
            "approvalRef": "approval:must-not-allow"
        })
        self.assertTrue(list(self.request_validator.iter_errors(request)))


if __name__ == "__main__":
    unittest.main()
