#!/usr/bin/env python3
"""Deterministic, in-memory AIE lifecycle fake for contract conformance tests.

This module never connects to Incus, executes commands, reads host paths, or
creates external resources. All time is supplied by the caller so lease and
cleanup behavior can be tested without sleeps or timers.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import hashlib
import re
from typing import Any

_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
_JOB_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class LifecycleError(ValueError):
    """Raised when a requested lifecycle transition is not permitted."""


@dataclass
class Lease:
    lease_id: str
    job_id: str
    target_digest: str
    expires_at: int
    state: str = "provisioned"
    execution_result: dict[str, Any] | None = None
    artifact_digest: str | None = None
    cleanup_attempts: int = 0
    cleanup_error: str | None = None
    evidence: list[dict[str, Any]] = field(default_factory=list)


class MockAIEProvider:
    """In-memory lease-bound lifecycle with idempotent cleanup semantics."""

    def __init__(self) -> None:
        self.leases: dict[str, Lease] = {}

    @staticmethod
    def _validate_digest(value: str, field_name: str) -> None:
        if not isinstance(value, str) or not _SHA256.fullmatch(value):
            raise LifecycleError(f"{field_name} must be sha256 followed by 64 lowercase hex characters")

    def provision(self, job_id: str, target_digest: str, now: int, lease_seconds: int) -> Lease:
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            raise LifecycleError("job_id must be a bounded identifier")
        self._validate_digest(target_digest, "target_digest")
        if isinstance(now, bool) or not isinstance(now, int) or now < 0:
            raise LifecycleError("now must be a non-negative integer")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 1 <= lease_seconds <= 86400:
            raise LifecycleError("lease_seconds must be between 1 and 86400")
        lease_id = f"lease-{job_id}"
        existing = self.leases.get(lease_id)
        if existing is not None:
            if existing.target_digest != target_digest:
                raise LifecycleError("job_id is already bound to a different target digest")
            if existing.state == "cleaned":
                raise LifecycleError("cleaned lease identifiers cannot be reused")
            return existing
        lease = Lease(lease_id, job_id, target_digest, now + lease_seconds)
        lease.evidence.append({"event": "provisioned", "at": now, "target_digest": target_digest})
        self.leases[lease_id] = lease
        return lease

    def execute(self, lease_id: str, result: dict[str, Any], now: int) -> Lease:
        lease = self._active(lease_id, now)
        if lease.state not in {"provisioned", "executed"}:
            raise LifecycleError(f"cannot execute lease in state {lease.state}")
        if not isinstance(result, dict) or not isinstance(result.get("success"), bool):
            raise LifecycleError("result must contain a boolean success field")
        lease.execution_result = dict(result)
        lease.state = "executed" if result["success"] else "execution_failed"
        lease.evidence.append({"event": lease.state, "at": now})
        return lease

    def export(self, lease_id: str, artifact_digest: str, now: int) -> Lease:
        lease = self._active(lease_id, now)
        if lease.state != "executed" or not lease.execution_result or not lease.execution_result["success"]:
            raise LifecycleError("export requires a successful execution")
        self._validate_digest(artifact_digest, "artifact_digest")
        lease.artifact_digest = artifact_digest
        lease.evidence.append({"event": "exported", "at": now, "artifact_digest": artifact_digest})
        return lease

    def cancel(self, lease_id: str, now: int) -> Lease:
        lease = self.leases.get(lease_id)
        if lease is None:
            raise LifecycleError("unknown lease")
        if lease.state == "cleaned":
            return lease
        if lease.state != "cancelled":
            lease.state = "cancelled"
            lease.evidence.append({"event": "cancelled", "at": now})
        return lease

    def cleanup(self, lease_id: str, now: int, *, fail: bool = False) -> Lease:
        lease = self.leases.get(lease_id)
        if lease is None:
            raise LifecycleError("unknown lease")
        if lease.state == "cleaned":
            return lease
        lease.cleanup_attempts += 1
        if fail:
            lease.cleanup_error = "simulated_cleanup_failure"
            lease.state = "cleanup_failed"
            lease.evidence.append({"event": "cleanup_failed", "at": now})
            return lease
        lease.cleanup_error = None
        lease.state = "cleaned"
        lease.evidence.append({"event": "cleaned", "at": now})
        return lease

    def reconcile_expired(self, now: int) -> list[Lease]:
        if isinstance(now, bool) or not isinstance(now, int) or now < 0:
            raise LifecycleError("now must be a non-negative integer")
        reconciled = []
        for lease in self.leases.values():
            if lease.state != "cleaned" and lease.expires_at <= now:
                lease.evidence.append({"event": "lease_expired", "at": now})
                reconciled.append(self.cleanup(lease.lease_id, now))
        return reconciled

    def _active(self, lease_id: str, now: int) -> Lease:
        lease = self.leases.get(lease_id)
        if lease is None:
            raise LifecycleError("unknown lease")
        if lease.state in {"cancelled", "cleaned", "cleanup_failed", "execution_failed"}:
            raise LifecycleError(f"lease is not executable in state {lease.state}")
        if isinstance(now, bool) or not isinstance(now, int) or now < 0:
            raise LifecycleError("now must be a non-negative integer")
        if lease.expires_at <= now:
            lease.state = "expired"
            lease.evidence.append({"event": "lease_expired", "at": now})
            raise LifecycleError("lease has expired")
        return lease


def digest_bytes(payload: bytes) -> str:
    """Return a content digest for test fixtures; no artifact is written."""
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    return "sha256:" + hashlib.sha256(payload).hexdigest()
