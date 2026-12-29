import unittest

from tools.aie_mock_lifecycle import LifecycleError, MockAIEProvider, digest_bytes


class MockLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.provider = MockAIEProvider()
        self.target = digest_bytes(b"immutable-target")
        self.artifact = digest_bytes(b"mock-export")
        self.lease = self.provider.provision("job-123", self.target, now=10, lease_seconds=60)

    def test_successful_provision_execute_export_and_cleanup(self):
        self.assertEqual(self.lease.state, "provisioned")
        self.provider.execute(self.lease.lease_id, {"success": True}, now=11)
        self.provider.export(self.lease.lease_id, self.artifact, now=12)
        cleaned = self.provider.cleanup(self.lease.lease_id, now=13)
        self.assertEqual(cleaned.state, "cleaned")
        self.assertEqual(cleaned.artifact_digest, self.artifact)
        self.assertEqual([e["event"] for e in cleaned.evidence],
                         ["provisioned", "executed", "exported", "cleaned"])

    def test_provision_is_idempotent_for_same_job_and_target(self):
        again = self.provider.provision("job-123", self.target, now=20, lease_seconds=30)
        self.assertIs(again, self.lease)
        self.assertEqual(len(self.provider.leases), 1)

    def test_job_cannot_be_rebound_to_different_target(self):
        with self.assertRaisesRegex(LifecycleError, "different target"):
            self.provider.provision("job-123", digest_bytes(b"other"), now=20, lease_seconds=30)

    def test_repeated_provision_rejects_expired_lease(self):
        provider = MockAIEProvider()
        target = digest_bytes(b"expiring-target")
        lease = provider.provision("job-expiring", target, now=10, lease_seconds=10)

        with self.assertRaisesRegex(LifecycleError, "existing lease has expired"):
            provider.provision("job-expiring", target, now=20, lease_seconds=10)
        self.assertEqual(lease.state, "expired")
        self.assertEqual(
            [event["event"] for event in lease.evidence].count("lease_expired"),
            1,
        )

        with self.assertRaisesRegex(LifecycleError, "existing lease has expired"):
            provider.provision("job-expiring", target, now=21, lease_seconds=10)
        self.assertEqual(
            [event["event"] for event in lease.evidence].count("lease_expired"),
            1,
        )

    def test_export_requires_successful_execution(self):
        with self.assertRaisesRegex(LifecycleError, "successful execution"):
            self.provider.export(self.lease.lease_id, self.artifact, now=11)
        self.provider.execute(self.lease.lease_id, {"success": False}, now=11)
        with self.assertRaisesRegex(LifecycleError, "execution_failed"):
            self.provider.export(self.lease.lease_id, self.artifact, now=12)

    def test_cancel_blocks_execution_and_cleanup_is_idempotent(self):
        self.provider.cancel(self.lease.lease_id, now=11)
        with self.assertRaisesRegex(LifecycleError, "cancelled"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=12)
        first = self.provider.cleanup(self.lease.lease_id, now=13)
        second = self.provider.cleanup(self.lease.lease_id, now=14)
        self.assertIs(first, second)
        self.assertEqual(first.cleanup_attempts, 1)

    def test_cleanup_failure_is_visible_and_reconcilable(self):
        failed = self.provider.cleanup(self.lease.lease_id, now=11, fail=True)
        self.assertEqual(failed.state, "cleanup_failed")
        self.assertEqual(failed.cleanup_error, "simulated_cleanup_failure")
        recovered = self.provider.cleanup(self.lease.lease_id, now=12)
        self.assertEqual(recovered.state, "cleaned")
        self.assertEqual(recovered.cleanup_attempts, 2)

    def test_expired_lease_is_reconciled(self):
        expired = self.provider.reconcile_expired(now=70)
        self.assertEqual(len(expired), 1)
        self.assertEqual(expired[0].state, "cleaned")
        self.assertIn("lease_expired", [e["event"] for e in expired[0].evidence])

    def test_cancel_cannot_hide_failed_cleanup_and_checkpoint_remains_valid(self):
        failed = self.provider.cleanup(self.lease.lease_id, now=11, fail=True)
        with self.assertRaisesRegex(LifecycleError, "cleanup is pending"):
            self.provider.cancel(self.lease.lease_id, now=12)
        self.assertEqual(failed.state, "cleanup_failed")
        self.assertEqual(failed.cleanup_error, "simulated_cleanup_failure")

        restored = MockAIEProvider.restore(self.provider.snapshot())
        restored_lease = restored.leases[self.lease.lease_id]
        self.assertEqual(restored_lease.state, "cleanup_failed")
        recovered = restored.cleanup(self.lease.lease_id, now=13)
        self.assertEqual(recovered.state, "cleaned")
        self.assertEqual(recovered.cleanup_attempts, 2)

    def test_expired_lease_cannot_execute(self):
        with self.assertRaisesRegex(LifecycleError, "expired"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=70)
        self.assertEqual(self.lease.state, "expired")

    def test_repeated_expired_operations_record_expiry_once(self):
        with self.assertRaisesRegex(LifecycleError, "expired"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=70)
        with self.assertRaisesRegex(LifecycleError, "expired"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=71)
        with self.assertRaisesRegex(LifecycleError, "existing lease has expired"):
            self.provider.provision("job-123", self.target, now=72, lease_seconds=30)

        expiry_events = [event for event in self.lease.evidence if event["event"] == "lease_expired"]
        self.assertEqual(len(expiry_events), 1)
        self.assertEqual(expiry_events[0]["at"], 70)

    def test_expired_lease_cannot_be_reactivated_by_clock_rollback(self):
        with self.assertRaisesRegex(LifecycleError, "expired"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=70)

        with self.assertRaisesRegex(LifecycleError, "state expired"):
            self.provider.execute(self.lease.lease_id, {"success": True}, now=69)
        with self.assertRaisesRegex(LifecycleError, "expired lease identifiers cannot be reused"):
            self.provider.provision("job-123", self.target, now=69, lease_seconds=30)
        with self.assertRaisesRegex(LifecycleError, "cannot cancel an expired lease"):
            self.provider.cancel(self.lease.lease_id, now=69)

        self.assertEqual(self.lease.state, "expired")
        self.assertEqual(
            [event["event"] for event in self.lease.evidence].count("lease_expired"),
            1,
        )

    def test_invalid_ids_digests_and_bounds_fail_closed(self):
        with self.assertRaises(LifecycleError):
            self.provider.provision("../host", self.target, now=0, lease_seconds=10)
        with self.assertRaises(LifecycleError):
            self.provider.provision("job-2", "sha256:bad", now=0, lease_seconds=10)
        with self.assertRaises(LifecycleError):
            self.provider.provision("job-3", self.target, now=0, lease_seconds=0)

    def test_cleaned_lease_id_cannot_be_reused(self):
        self.provider.cleanup(self.lease.lease_id, now=11)
        with self.assertRaisesRegex(LifecycleError, "cannot be reused"):
            self.provider.provision("job-123", self.target, now=12, lease_seconds=30)

    def test_controller_restart_preserves_lease_and_idempotency(self):
        self.provider.execute(self.lease.lease_id, {"success": True}, now=11)
        restored = MockAIEProvider.restore(self.provider.snapshot())
        self.assertEqual(restored.leases[self.lease.lease_id].state, "executed")
        again = restored.provision("job-123", self.target, now=12, lease_seconds=20)
        self.assertEqual(again.lease_id, self.lease.lease_id)
        self.assertEqual(len(restored.leases), 1)
        restored.export(self.lease.lease_id, self.artifact, now=13)
        self.assertEqual(restored.leases[self.lease.lease_id].artifact_digest, self.artifact)

    def test_snapshot_rejects_unknown_schema_and_duplicate_leases(self):
        with self.assertRaisesRegex(LifecycleError, "schema_version"):
            MockAIEProvider.restore({"schema_version": 99, "leases": []})
        snapshot = self.provider.snapshot()
        snapshot["leases"].append(dict(snapshot["leases"][0]))
        with self.assertRaisesRegex(LifecycleError, "duplicate"):
            MockAIEProvider.restore(snapshot)

    def test_execution_and_checkpoint_redact_secret_fields_recursively(self):
        self.provider.execute(
            self.lease.lease_id,
            {"success": True, "access_token": "top-secret",
             "metadata": {"Authorization": "Bearer secret", "safe": "visible"}},
            now=11,
        )
        snapshot = self.provider.snapshot()
        restored = MockAIEProvider.restore(snapshot)
        result = restored.leases[self.lease.lease_id].execution_result
        self.assertEqual(result["access_token"], "[REDACTED]")
        self.assertEqual(result["metadata"]["Authorization"], "[REDACTED]")
        self.assertEqual(result["metadata"]["safe"], "visible")
        self.assertNotIn("top-secret", repr(snapshot))
        self.assertNotIn("Bearer secret", repr(snapshot))

    def test_restore_rejects_impossible_state_and_inconsistent_execution(self):
        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["state"] = "exported"
        with self.assertRaisesRegex(LifecycleError, "invalid lease state"):
            MockAIEProvider.restore(snapshot)

        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["state"] = "executed"
        with self.assertRaisesRegex(LifecycleError, "successful execution"):
            MockAIEProvider.restore(snapshot)

    def test_restore_rejects_invalid_cleanup_and_evidence_metadata(self):
        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["cleanup_attempts"] = True
        with self.assertRaisesRegex(LifecycleError, "cleanup_attempts"):
            MockAIEProvider.restore(snapshot)

        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["evidence"][0]["at"] = -1
        with self.assertRaisesRegex(LifecycleError, "non-negative integer"):
            MockAIEProvider.restore(snapshot)

        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["cleanup_error"] = "credential=should-not-be-persisted"
        with self.assertRaisesRegex(LifecycleError, "unexpected cleanup error"):
            MockAIEProvider.restore(snapshot)

    def test_restore_sanitizes_untrusted_execution_checkpoint(self):
        self.provider.execute(
            self.lease.lease_id,
            {"success": True, "safe": "ok"},
            now=11,
        )
        snapshot = self.provider.snapshot()
        snapshot["leases"][0]["execution_result"]["api_key"] = "untrusted-secret"
        restored = MockAIEProvider.restore(snapshot)
        exported = restored.snapshot()
        self.assertEqual(
            exported["leases"][0]["execution_result"]["api_key"],
            "[REDACTED]",
        )
        self.assertNotIn("untrusted-secret", repr(exported))


if __name__ == "__main__":
    unittest.main()
