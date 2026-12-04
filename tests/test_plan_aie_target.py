import copy
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("aie_plan", ROOT / "tools" / "plan-aie-target.py")
PLANNER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PLANNER)

TARGET = {
    "schema_version": 1, "target_id": "kde-neon-user-noble-amd64",
    "os": {"id": "ubuntu", "version": "24.04"}, "architecture": "x86_64", "abi": "gnu",
    "libc": {"name": "glibc"}, "userspace": {"provider": "bdfs", "id": "ubuntu-noble"},
    "execution_mode": "virtual_machine",
    "required_capabilities": ["chroot", "live-build", "loop_devices"],
    "resources": {"cpu": 4, "memory_mib": 8192, "disk_gib": 40},
    "provenance": {"source_repository": "Interested-Deving-1896/kde-neon-editions",
                   "source_commit": "a" * 40, "source_digest": "sha256:" + "b" * 64},
}

ENVIRONMENT = {
    "environment_id": "ubuntu-noble-vm-test", "environment_revision": "c" * 40, "environment_digest": "sha256:" + "d" * 64,
    "os_id": "ubuntu", "os_version": "24.04",
    "architecture": "x86_64", "abi": "gnu", "libc": "glibc",
    "userspace_provider": "bdfs", "userspace_id": "ubuntu-noble",
    "capabilities": ["chroot", "live-build", "loop_devices"],
    "execution_modes": ["virtual_machine"],
    "max_resources": {"cpu": 8, "memory_mib": 16384, "disk_gib": 80},
    "image_formats": ["incus-vm"], "availability": "available",
}

PROVIDER = {"schema_version": 1, "provider_id": "mock-bdfs-incus",
            "environments": [ENVIRONMENT]}


class AiePlanTests(unittest.TestCase):
    def test_empty_bdfs_registry_fails_closed_as_unavailable(self):
        result = PLANNER.plan_target(TARGET, {"schema_version": 1, "provider_id": "bdfs", "environments": []})
        self.assertEqual(result["decision"], "unavailable")
        self.assertFalse(result["side_effects"])
        self.assertIn("no_matching_verified_environment", result["reasons"])

    def test_matching_mock_environment_is_ready(self):
        result = PLANNER.plan_target(TARGET, PROVIDER)
        self.assertEqual(result["decision"], "ready")
        self.assertEqual(result["environment_id"], "ubuntu-noble-vm-test")
        self.assertEqual(result["environment_digest"], "sha256:" + "d" * 64)
        self.assertFalse(result["side_effects"])

    def test_prefers_a_ready_environment_over_an_unavailable_match(self):
        provider = copy.deepcopy(PROVIDER)
        unavailable = copy.deepcopy(ENVIRONMENT)
        unavailable["environment_id"] = "ubuntu-noble-not-ready"
        unavailable["availability"] = "unavailable"
        provider["environments"] = [unavailable, ENVIRONMENT]
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "ready")
        self.assertEqual(result["environment_id"], "ubuntu-noble-vm-test")

    def test_missing_capability_is_unsupported(self):
        provider = copy.deepcopy(PROVIDER)
        provider["environments"][0]["capabilities"].remove("loop_devices")
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "unsupported")
        self.assertTrue(any("missing_capabilities" in reason for reason in result["reasons"]))

    def test_resource_overcommit_is_unsupported(self):
        provider = copy.deepcopy(PROVIDER)
        provider["environments"][0]["max_resources"]["cpu"] = 2
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "unsupported")
        self.assertIn("resource_limit_exceeded:cpu", result["reasons"])

    def test_unavailable_environment_is_not_selected(self):
        provider = copy.deepcopy(PROVIDER)
        provider["environments"][0]["availability"] = "unavailable"
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "unavailable")
        self.assertIn("environment_not_available", result["reasons"])

    def test_missing_image_format_is_unsupported(self):
        provider = copy.deepcopy(PROVIDER)
        provider["environments"][0]["image_formats"] = []
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "unsupported")
        self.assertIn("no_compatible_image_format", result["reasons"])

    def test_rejects_malformed_availability_without_crashing(self):
        provider = copy.deepcopy(PROVIDER)
        provider["environments"][0]["availability"] = []
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "invalid")

    def test_rejects_endpoint_smuggling_in_provider_manifest(self):
        provider = copy.deepcopy(PROVIDER)
        provider["incus_endpoint"] = "production"
        result = PLANNER.plan_target(TARGET, provider)
        self.assertEqual(result["decision"], "invalid")


if __name__ == "__main__":
    unittest.main()
