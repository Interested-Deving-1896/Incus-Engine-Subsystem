"""Offline tests for the read-only IES local provider."""
import json
import os
import tempfile
import unittest
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
import sys
sys.path.insert(0, str(ROOT / "provider"))
from ies_runtime_provider import Policy, ProviderError, RuntimeProvider


class FakeIncus:
    def __init__(self):
        self.calls = []

    def inspect_instance(self, project, instance, timeout):
        self.calls.append((project, instance, timeout))
        return {
            "name": instance,
            "status": "Running",
            "status_code": 103,
            "type": "container",
            "architecture": "x86_64",
            "volatile.eth0.host_name": "veth-test",
            "config": {"user.password": "must-not-be-returned"}
        }


class ProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.policy_path = self.root / "policy.json"
        self.policy_path.write_text(json.dumps({
            "principals": [{"uid": os.getuid(), "scopes": ["ies.instances.inspect"]}]
        }), encoding="utf-8")
        self.policy_path.chmod(0o600)
        self.policy = Policy(self.policy_path)
        self.incus = FakeIncus()
        self.provider = RuntimeProvider(
            self.policy, self.root / "state.sqlite3", self.incus,
            "/run/ies/runtime.sock"
        )

    def tearDown(self):
        self.temp.cleanup()

    def request(self, **overrides):
        value = {
            "contract_version": "1.0.0",
            "request_id": str(uuid.uuid4()),
            "operation_id": "instances.inspect",
            "target": {"project": "default", "instance": "test-guest"},
            "parameters": {},
            "timeout_ms": 5000,
            "idempotency_key": "test-key-00000001"
        }
        value.update(overrides)
        return value

    def test_discovery_advertises_only_read_only_operation_as_supported(self):
        states = {x["operation_id"]: x["state"]
                  for x in self.provider.capabilities()["capabilities"]}
        self.assertEqual(states["instances.inspect"], "supported")
        self.assertEqual(states["instances.create"], "unsupported")
        self.assertEqual(states["instances.delete"], "unsupported")

    def test_inspect_returns_safe_result_and_readback_evidence(self):
        response, status = self.provider.submit(self.request(), os.getuid())
        self.assertEqual(status, 200)
        self.assertEqual(response["state"], "succeeded")
        self.assertEqual(response["evidence"]["verification"]["method"], "incus-api-readback")
        self.assertNotIn("config", response["result"])
        self.assertNotIn("volatile.eth0.host_name", response["result"])
        self.assertEqual(len(self.incus.calls), 1)

    def test_idempotent_retry_returns_stored_result_without_second_incus_call(self):
        request = self.request()
        first, _ = self.provider.submit(request, os.getuid())
        second, _ = self.provider.submit(request, os.getuid())
        self.assertEqual(first, second)
        self.assertEqual(len(self.incus.calls), 1)

    def test_reusing_idempotency_key_with_changed_body_is_rejected(self):
        request = self.request()
        self.provider.submit(request, os.getuid())
        changed = dict(request)
        changed["target"] = {"project": "default", "instance": "other"}
        with self.assertRaises(ProviderError) as caught:
            self.provider.submit(changed, os.getuid())
        self.assertEqual(caught.exception.code, "IDEMPOTENCY_CONFLICT")

    def test_mutation_is_not_implemented_even_for_authorized_principal(self):
        request = self.request(operation_id="instances.create")
        with self.assertRaises(ProviderError) as caught:
            self.provider.submit(request, os.getuid())
        self.assertEqual(caught.exception.code, "CAPABILITY_UNSUPPORTED")
        self.assertEqual(self.incus.calls, [])

    def test_missing_scope_fails_closed(self):
        with self.assertRaises(ProviderError) as caught:
            self.provider.submit(self.request(), os.getuid() + 1)
        self.assertEqual(caught.exception.code, "AUTHORIZATION_DENIED")

    def test_invalid_instance_name_is_rejected_before_incus_access(self):
        request = self.request(target={"project": "default", "instance": "../escape"})
        with self.assertRaises(ProviderError) as caught:
            self.provider.submit(request, os.getuid())
        self.assertEqual(caught.exception.code, "INVALID_REQUEST")
        self.assertEqual(self.incus.calls, [])

    def test_operation_records_are_principal_scoped(self):
        request = self.request()
        response, _ = self.provider.submit(request, os.getuid())
        with self.assertRaises(ProviderError):
            self.provider.get_operation(request["request_id"], os.getuid() + 1)
        self.assertEqual(response["state"], "succeeded")


if __name__ == "__main__":
    unittest.main()
