import copy
import json
from pathlib import Path
import unittest

from jsonschema import Draft202012Validator

from tools.aie_incus_admission import admit_request, validate_policy


def policy():
    return {
        "schema_version": 1,
        "provider_id": "incus-disposable",
        "enabled": False,
        "disposable_project": {
            "name": "aie-ci-disposable",
            "operator_designated": False,
        },
        "allowed_profiles": ["default-ci"],
        "allowed_images": ["a" * 64],
        "allowed_instance_types": ["container"],
        "allowed_workloads": ["linux-smoke"],
        "max_resources": {"cpu": 4, "memory_mib": 4096, "disk_gib": 40},
        "max_lease_seconds": 1800,
    }


def request():
    return {
        "project": "aie-ci-disposable",
        "profile": "default-ci",
        "image_fingerprint": "a" * 64,
        "instance_type": "container",
        "workload_id": "linux-smoke",
        "resources": {"cpu": 2, "memory_mib": 2048, "disk_gib": 20},
        "lease_seconds": 600,
    }


class IncusAdmissionTests(unittest.TestCase):
    def test_fail_closed_example_matches_json_schema(self):
        root = Path(__file__).resolve().parents[1]
        schema = json.loads((root / "schemas/aie-incus-disposable-policy.schema.json").read_text())
        example = json.loads((root / "examples/aie-incus-disposable-policy.example.json").read_text())
        Draft202012Validator.check_schema(schema)
        self.assertEqual(list(Draft202012Validator(schema).iter_errors(example)), [])

    def test_example_policy_is_valid_but_fail_closed(self):
        self.assertEqual(validate_policy(policy()), [])
        result = admit_request(policy(), request())
        self.assertEqual(result["decision"], "blocked")
        self.assertFalse(result["side_effects"])
        self.assertIn("live_provider_not_enabled_or_operator_designated", result["reasons"])

    def test_unknown_request_fields_are_rejected(self):
        candidate = request()
        candidate["remote"] = "production"
        result = admit_request(policy(), candidate)
        self.assertEqual(result["decision"], "rejected")
        self.assertIn("request: fields do not match the version-1 contract", result["reasons"])

    def test_project_profile_image_and_workload_are_allowlisted(self):
        for key, value, reason in (
            ("project", "default", "project_not_operator_designated"),
            ("profile", "privileged", "profile_not_allowlisted"),
            ("image_fingerprint", "b" * 64, "image_fingerprint_not_allowlisted"),
            ("workload_id", "arbitrary-shell", "workload_not_allowlisted"),
        ):
            candidate = request()
            candidate[key] = value
            self.assertIn(reason, admit_request(policy(), candidate)["reasons"])

    def test_malformed_allowlist_and_limit_requests_are_rejected(self):
        cases = []
        candidate = request()
        candidate["profile"] = ""
        cases.append(candidate)
        candidate = request()
        candidate["image_fingerprint"] = "not-a-fingerprint"
        cases.append(candidate)
        candidate = request()
        candidate["resources"]["cpu"] = 0
        cases.append(candidate)
        candidate = request()
        candidate["lease_seconds"] = 0
        cases.append(candidate)

        for candidate in cases:
            with self.subTest(candidate=candidate):
                result = admit_request(policy(), candidate)
                self.assertEqual(result["decision"], "rejected")
                self.assertFalse(result["side_effects"])
                self.assertNotIn(
                    "live_provider_not_enabled_or_operator_designated",
                    result["reasons"],
                )

    def test_instance_type_and_resource_limits_fail_closed(self):
        candidate = request()
        candidate["instance_type"] = "virtual-machine"
        self.assertIn("instance_type_not_allowlisted", admit_request(policy(), candidate)["reasons"])
        candidate = request()
        candidate["resources"]["cpu"] = 5
        self.assertIn("resource_limit_exceeded:cpu", admit_request(policy(), candidate)["reasons"])

    def test_boolean_is_not_accepted_as_integer_resource_or_lease(self):
        candidate = request()
        candidate["resources"]["cpu"] = True
        self.assertIn("resources_invalid", admit_request(policy(), candidate)["reasons"])
        candidate = request()
        candidate["lease_seconds"] = True
        self.assertIn("lease_limit_exceeded", admit_request(policy(), candidate)["reasons"])

    def test_policy_cannot_enable_live_execution_in_this_contract(self):
        candidate = copy.deepcopy(policy())
        candidate["enabled"] = True
        result = admit_request(candidate, request())
        self.assertEqual(result["decision"], "invalid_policy")
        self.assertFalse(result["side_effects"])

    def test_operator_designation_is_not_inferred(self):
        candidate = copy.deepcopy(policy())
        candidate["disposable_project"]["operator_designated"] = True
        result = admit_request(candidate, request())
        self.assertEqual(result["decision"], "invalid_policy")

    def test_invalid_policy_blocks_every_request(self):
        candidate = copy.deepcopy(policy())
        candidate["allowed_images"] = ["latest"]
        result = admit_request(candidate, request())
        self.assertEqual(result["decision"], "invalid_policy")
        self.assertFalse(result["side_effects"])


if __name__ == "__main__":
    unittest.main()
