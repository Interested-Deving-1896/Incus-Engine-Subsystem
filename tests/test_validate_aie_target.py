import copy
import importlib.util
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tools" / "validate-aie-target.py"
SPEC = importlib.util.spec_from_file_location("validate_aie_target", MODULE_PATH)
VALIDATOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(VALIDATOR)

VALID_TARGET = {
    "schema_version": 1,
    "target_id": "kde-neon-user-noble-amd64",
    "os": {"id": "ubuntu", "version": "24.04"},
    "architecture": "x86_64",
    "abi": "gnu",
    "libc": {"name": "glibc"},
    "userspace": {"provider": "bdfs", "id": "ubuntu-noble"},
    "execution_mode": "virtual_machine",
    "required_capabilities": ["chroot", "live-build", "loop_devices"],
    "resources": {"cpu": 4, "memory_mib": 8192, "disk_gib": 40},
    "image_format_preferences": ["incus-vm"],
    "provenance": {
        "source_repository": "Interested-Deving-1896/kde-neon-editions",
        "source_commit": "a" * 40,
        "source_digest": "sha256:" + "b" * 64,
    },
}


class TargetDescriptorTests(unittest.TestCase):
    def test_accepts_kde_neon_vm_target(self):
        self.assertEqual(VALIDATOR.validate_target(VALID_TARGET), [])

    def test_rejects_unknown_host_control_fields(self):
        target = copy.deepcopy(VALID_TARGET)
        target["incus_endpoint"] = "production"
        self.assertTrue(any("unknown fields: incus_endpoint" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_unpinned_source_commit(self):
        target = copy.deepcopy(VALID_TARGET)
        target["provenance"]["source_commit"] = "main"
        self.assertTrue(any("provenance.source_commit" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_duplicate_capabilities(self):
        target = copy.deepcopy(VALID_TARGET)
        target["required_capabilities"].append("chroot")
        self.assertTrue(any("duplicate entries" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_out_of_range_resources(self):
        target = copy.deepcopy(VALID_TARGET)
        target["resources"]["cpu"] = 0
        self.assertTrue(any("resources.cpu" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_unknown_execution_mode(self):
        target = copy.deepcopy(VALID_TARGET)
        target["execution_mode"] = "guess_from_host"
        self.assertTrue(any("execution_mode" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_unhashable_execution_mode(self):
        target = copy.deepcopy(VALID_TARGET)
        target["execution_mode"] = []
        self.assertTrue(any("execution_mode" in e for e in VALIDATOR.validate_target(target)))

    def test_rejects_non_object_input(self):
        self.assertTrue(VALIDATOR.validate_target([]))


if __name__ == "__main__":
    unittest.main()
