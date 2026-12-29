#!/usr/bin/env python3
"""Deterministic, in-memory AIE lifecycle fake for contract conformance tests.

This module never connects to Incus, executes commands, reads host paths, or
creates external resources. All time is supplied by the caller so lease and
cleanup behavior can be tested without sleeps or timers.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import copy
import hashlib
import re
from typing import Any

_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
_JOB_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_SENSITIVE_KEY = re.compile(
    r"(?:token|password|passwd|secret|credential|authorization|private[_-]?key|api[_-]?key)",
    re.IGNORECASE,
)
_REDACTED = "[REDACTED]"
_EVIDENCE_FIELDS = {
    "provisioned": {"event", "at", "target_digest"},
    "executed": {"event", "at"},
    "execution_failed": {"event", "at"},
    "exported": {"event", "at", "artifact_digest"},
    "cancelled": {"event", "at"},
    "lease_expired": {"event", "at"},
    "cleanup_failed": {"event", "at"},
    "cleaned": {"event", "at"},
}


class LifecycleError(ValueError):
    """Raised when a requested lifecycle transition is not permitted."""


def _redact(value: Any) -> Any:
    """Return a copy with secret-bearing mapping values removed."""
    if isinstance(value, dict):
        return {
            key: _REDACTED if isinstance(key, str) and _SENSITIVE_KEY.search(key)
            else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    if isinstance(value, tuple):
        return [_redact(item) for item in value]
    return copy.deepcopy(value)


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
    """In-memory lease-bound lifecycle with restart and cleanup semantics."""

    SNAPSHOT_VERSION = 1

    def __init__(self) -> None:
        self.leases: dict[str, Lease] = {}

    @staticmethod
    def _validate_digest(value: str, field_name: str) -> None:
        if not isinstance(value, str) or not _SHA256.fullmatch(value):
            raise LifecycleError(
                f"{field_name} must be sha256 followed by 64 lowercase hex characters"
            )

    @staticmethod
    def _validate_time(now: int) -> None:
        if isinstance(now, bool) or not isinstance(now, int) or now < 0:
            raise LifecycleError("now must be a non-negative integer")

    @classmethod
    def _validate_evidence(cls, evidence: Any) -> None:
        if not isinstance(evidence, list):
            raise LifecycleError("snapshot contains invalid evidence")
        for item in evidence:
            if not isinstance(item, dict) or not isinstance(item.get("event"), str):
                raise LifecycleError("snapshot contains invalid evidence")
            event = item["event"]
            if event not in _EVIDENCE_FIELDS or set(item) != _EVIDENCE_FIELDS[event]:
                raise LifecycleError("snapshot contains an invalid evidence event")
            cls._validate_time(item["at"])
            if event == "provisioned":
                cls._validate_digest(item["target_digest"], "evidence target_digest")
            if event == "exported":
                cls._validate_digest(item["artifact_digest"], "evidence artifact_digest")

    @classmethod
    def _validate_lease_state(cls, lease: Lease) -> None:
        states = {
            "provisioned", "executed", "execution_failed", "cancelled",
            "expired", "cleanup_failed", "cleaned",
        }
        if lease.state not in states:
            raise LifecycleError("snapshot contains an invalid lease state")

        result = lease.execution_result
        if result is not None:
            if not isinstance(result, dict) or not isinstance(result.get("success"), bool):
                raise LifecycleError("snapshot contains an invalid execution result")
        if lease.state == "provisioned" and result is not None:
            raise LifecycleError("provisioned lease cannot contain an execution result")
        if lease.state == "executed" and (result is None or result["success"] is not True):
            raise LifecycleError("executed lease requires a successful execution result")
        if lease.state == "execution_failed" and (result is None or result["success"] is not False):
            raise LifecycleError("failed lease requires a failed execution result")
        if lease.artifact_digest is not None:
            cls._validate_digest(lease.artifact_digest, "artifact_digest")
            if result is None or result.get("success") is not True:
                raise LifecycleError("artifact requires a successful execution result")
        if isinstance(lease.cleanup_attempts, bool) or not isinstance(lease.cleanup_attempts, int) or lease.cleanup_attempts < 0:
            raise LifecycleError("snapshot contains invalid cleanup_attempts")
        if lease.state == "cleanup_failed":
            if lease.cleanup_attempts < 1 or lease.cleanup_error != "simulated_cleanup_failure":
                raise LifecycleError("cleanup_failed lease has inconsistent cleanup metadata")
        elif lease.cleanup_error is not None:
            raise LifecycleError("snapshot contains an unexpected cleanup error")
        if lease.state == "cleaned" and lease.cleanup_attempts < 1:
            raise LifecycleError("cleaned lease must record a cleanup attempt")
        cls._validate_evidence(lease.evidence)

    def snapshot(self) -> dict[str, Any]:
        """Return a JSON-compatible, secret-redacted controller checkpoint."""
        return {
            "schema_version": self.SNAPSHOT_VERSION,
            "leases": [_redact(asdict(lease)) for lease in self.leases.values()],
        }

    @classmethod
    def restore(cls, snapshot: dict[str, Any]) -> "MockAIEProvider":
        """Restore a controller from a validated checkpoint without side effects."""
        if not isinstance(snapshot, dict) or set(snapshot) != {"schema_version", "leases"}:
            raise LifecycleError("snapshot must contain only schema_version and leases")
        version = snapshot["schema_version"]
        if isinstance(version, bool) or not isinstance(version, int) or version != cls.SNAPSHOT_VERSION:
            raise LifecycleError("unsupported snapshot schema_version")
        entries = snapshot["leases"]
        if not isinstance(entries, list):
            raise LifecycleError("snapshot leases must be a list")

        provider = cls()
        expected_fields = set(Lease.__dataclass_fields__)
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != expected_fields:
                raise LifecycleError("snapshot lease entries have an invalid shape")
            # Sanitize even externally supplied checkpoints before retaining them.
            safe_entry = _redact(copy.deepcopy(entry))
            try:
                lease = Lease(**safe_entry)
            except (TypeError, ValueError) as exc:
                raise LifecycleError("snapshot contains an invalid lease") from exc
            if (
                not isinstance(lease.lease_id, str)
                or not isinstance(lease.job_id, str)
                or lease.lease_id != f"lease-{lease.job_id}"
                or not _JOB_ID.fullmatch(lease.job_id)
            ):
                raise LifecycleError("snapshot contains an invalid lease identity")
            cls._validate_digest(lease.target_digest, "target_digest")
            if isinstance(lease.expires_at, bool) or not isinstance(lease.expires_at, int) or lease.expires_at < 0:
                raise LifecycleError("snapshot contains an invalid expiry")
            if lease.lease_id in provider.leases:
                raise LifecycleError("snapshot contains duplicate lease identifiers")
            cls._validate_lease_state(lease)
            provider.leases[lease.lease_id] = lease
        return provider

    @staticmethod
    def _record_expiry(lease: Lease, now: int) -> None:
        """Record the first observed expiry once across all lifecycle paths."""
        if not any(event.get("event") == "lease_expired" for event in lease.evidence):
            lease.evidence.append({"event": "lease_expired", "at": now})

    def provision(self, job_id: str, target_digest: str, now: int, lease_seconds: int) -> Lease:
        if not isinstance(job_id, str) or not _JOB_ID.fullmatch(job_id):
            raise LifecycleError("job_id must be a bounded identifier")
        self._validate_digest(target_digest, "target_digest")
        self._validate_time(now)
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 1 <= lease_seconds <= 86400:
            raise LifecycleError("lease_seconds must be between 1 and 86400")
        lease_id = f"lease-{job_id}"
        existing = self.leases.get(lease_id)
        if existing is not None:
            if existing.target_digest != target_digest:
                raise LifecycleError("job_id is already bound to a different target digest")
            if existing.state == "cleaned":
                raise LifecycleError("cleaned lease identifiers cannot be reused")
            if existing.state == "expired":
                raise LifecycleError("existing lease has expired; expired lease identifiers cannot be reused")
            if existing.expires_at <= now and existing.state not in {"cancelled", "cleanup_failed"}:
                existing.state = "expired"
                self._record_expiry(existing, now)
                raise LifecycleError("existing lease has expired")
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
        lease.execution_result = _redact(result)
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
        self._validate_time(now)
        lease = self.leases.get(lease_id)
        if lease is None:
            raise LifecycleError("unknown lease")
        if lease.state == "cleaned":
            return lease
        if lease.state == "expired":
            raise LifecycleError("cannot cancel an expired lease")
        if lease.state == "cleanup_failed":
            raise LifecycleError("cannot cancel lease while cleanup is pending")
        if lease.state != "cancelled":
            lease.state = "cancelled"
            lease.evidence.append({"event": "cancelled", "at": now})
        return lease

    def cleanup(self, lease_id: str, now: int, *, fail: bool = False) -> Lease:
        self._validate_time(now)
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
        self._validate_time(now)
        reconciled = []
        for lease in self.leases.values():
            if lease.state != "cleaned" and lease.expires_at <= now:
                self._record_expiry(lease, now)
                reconciled.append(self.cleanup(lease.lease_id, now))
        return reconciled

    def _active(self, lease_id: str, now: int) -> Lease:
        self._validate_time(now)
        lease = self.leases.get(lease_id)
        if lease is None:
            raise LifecycleError("unknown lease")
        if lease.state in {"cancelled", "cleaned", "cleanup_failed", "execution_failed", "expired"}:
            raise LifecycleError(f"lease is not executable in state {lease.state}")
        if lease.expires_at <= now:
            lease.state = "expired"
            self._record_expiry(lease, now)
            raise LifecycleError("lease has expired")
        return lease


def digest_bytes(payload: bytes) -> str:
    """Return a content digest for test fixtures; no artifact is written."""
    if not isinstance(payload, bytes):
        raise TypeError("payload must be bytes")
    return "sha256:" + hashlib.sha256(payload).hexdigest()
