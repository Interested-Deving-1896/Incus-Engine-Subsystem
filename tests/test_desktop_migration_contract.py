"""Conformance tests for the proposed IES Desktop Migration Contract v1.

These tests validate message shape only. They do not implement an API, authorize
operations, or prove that any migration backend is available.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker


ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas/desktop-migration/v1/contract.schema.json"


def load_validator() -> Draft202012Validator:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


class DesktopMigrationContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.validator = load_validator()

    def assert_valid_message(self, message: dict) -> None:
        errors = sorted(self.validator.iter_errors(message), key=lambda e: list(e.path))
        self.assertEqual([], errors, "\n".join(error.message for error in errors))

    def assert_invalid_message(self, message: dict) -> None:
        self.assertTrue(
            list(self.validator.iter_errors(message)),
            f"Message unexpectedly validated: {message!r}",
        )

    def test_all_six_message_kinds_validate(self) -> None:
        messages = [
            {
                "contractVersion": "1.0",
                "kind": "capability.request",
                "requestId": "req-001",
                "source": "kim",
            },
            {
                "contractVersion": "1.0",
                "kind": "capability.response",
                "requestId": "req-002",
                "capabilities": {
                    "discovery": True,
                    "backup": True,
                    "verification": True,
                    "guestImport": False,
                    "supportedSourceFamilies": ["linux"],
                    "supportedArchitectures": ["x86_64"],
                    "backendIds": ["incus-local"],
                },
            },
            {
                "contractVersion": "1.0",
                "kind": "migration.plan.request",
                "requestId": "req-003",
                "sourceSelection": ["user-data"],
                "destination": {
                    "backendId": "incus-local",
                    "guestType": "container",
                    "architecture": "x86_64",
                },
            },
            {
                "contractVersion": "1.0",
                "kind": "migration.plan",
                "requestId": "req-004",
                "planId": "plan-004",
                "portability": "portable-data",
                "actions": ["backup", "verify"],
                "warnings": [],
                "estimatedBytes": 4096,
            },
            {
                "contractVersion": "1.0",
                "kind": "migration.approval",
                "planId": "plan-004",
                "approvedActions": ["backup", "verify"],
                "approvedAt": "2026-12-27T12:00:00Z",
                "sourceRetained": True,
            },
            {
                "contractVersion": "1.0",
                "kind": "migration.status",
                "operationId": "operation-004",
                "state": "verifying",
                "occurredAt": "2026-12-27T12:01:00Z",
                "message": "Integrity verification in progress",
                "recoverable": True,
            },
        ]
        for message in messages:
            with self.subTest(kind=message["kind"]):
                self.assert_valid_message(message)

    def test_unknown_contract_version_fails_closed(self) -> None:
        self.assert_invalid_message({
            "contractVersion": "2.0",
            "kind": "capability.request",
            "requestId": "req-version",
        })

    def test_unknown_message_property_is_rejected(self) -> None:
        self.assert_invalid_message({
            "contractVersion": "1.0",
            "kind": "capability.request",
            "requestId": "req-extra",
            "unexpectedPrivilegedFlag": True,
        })

    def test_empty_source_selection_is_rejected(self) -> None:
        self.assert_invalid_message({
            "contractVersion": "1.0",
            "kind": "migration.plan.request",
            "requestId": "req-empty",
            "sourceSelection": [],
            "destination": {
                "backendId": "incus-local",
                "guestType": "container",
            },
        })

    def test_invalid_timestamp_is_rejected(self) -> None:
        self.assert_invalid_message({
            "contractVersion": "1.0",
            "kind": "migration.status",
            "operationId": "operation-time",
            "state": "failed",
            "occurredAt": "not-a-timestamp",
        })

    def test_unsupported_portability_classification_is_representable(self) -> None:
        self.assert_valid_message({
            "contractVersion": "1.0",
            "kind": "migration.plan",
            "requestId": "req-unsupported",
            "planId": "plan-unsupported",
            "portability": "unsupported",
            "actions": [],
            "warnings": ["No compatible import adapter is available."],
        })


if __name__ == "__main__":
    unittest.main(verbosity=2)
