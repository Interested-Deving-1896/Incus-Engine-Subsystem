#!/usr/bin/env python3
"""Fail-closed admission checks for a future disposable Incus provider.

This module is deliberately side-effect-free. It does not connect to Incus,
resolve a remote, import images, create instances, execute workloads, or clean
up resources. A live transport must be implemented and separately qualified.
"""
from __future__ import annotations

import re
from typing import Any

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_WORKLOAD = re.compile(r"^[a-z0-9][a-z0-9._-]{0,127}$")
_RESOURCE_BOUNDS = {
    "cpu": (1, 256),
    "memory_mib": (256, 1048576),
    "disk_gib": (1, 65536),
}
_POLICY_FIELDS = {
    "schema_version", "provider_id", "enabled", "disposable_project",
    "allowed_profiles", "allowed_images", "allowed_instance_types",
    "allowed_workloads", "max_resources", "max_lease_seconds",
}
_REQUEST_FIELDS = {
    "project", "profile", "image_fingerprint", "instance_type",
    "workload_id", "resources", "lease_seconds",
}


def _identifier(value: Any, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _string_list(value: Any, pattern: re.Pattern[str] | None = None) -> bool:
    if not isinstance(value, list):
        return False
    if any(not isinstance(item, str) or not item for item in value):
        return False
    if len(value) != len(set(value)):
        return False
    return pattern is None or all(pattern.fullmatch(item) for item in value)


def _resources_valid(value: Any) -> bool:
    if not isinstance(value, dict) or set(value) != set(_RESOURCE_BOUNDS):
        return False
    for name, (minimum, maximum) in _RESOURCE_BOUNDS.items():
        item = value.get(name)
        if isinstance(item, bool) or not isinstance(item, int) or not minimum <= item <= maximum:
            return False
    return True


def validate_policy(policy: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(policy, dict):
        return ["policy: expected an object"]
    if set(policy) != _POLICY_FIELDS:
        errors.append("policy: fields do not match the version-1 contract")
    if policy.get("schema_version") != 1 or isinstance(policy.get("schema_version"), bool):
        errors.append("policy.schema_version: expected integer 1")
    if not _identifier(policy.get("provider_id"), _WORKLOAD):
        errors.append("policy.provider_id: invalid identifier")
    if policy.get("enabled") is not False:
        errors.append("policy.enabled: live execution must remain disabled in this contract version")
    project = policy.get("disposable_project")
    if not isinstance(project, dict) or set(project) != {"name", "operator_designated"}:
        errors.append("policy.disposable_project: invalid shape")
    else:
        if not _identifier(project.get("name"), _IDENTIFIER):
            errors.append("policy.disposable_project.name: invalid identifier")
        if project.get("operator_designated") is not False:
            errors.append("policy.disposable_project.operator_designated: must remain false until operator designation")
    if not _string_list(policy.get("allowed_profiles")):
        errors.append("policy.allowed_profiles: expected unique non-empty strings")
    if not _string_list(policy.get("allowed_images"), _SHA256):
        errors.append("policy.allowed_images: expected unique SHA-256 fingerprints")
    instance_types = policy.get("allowed_instance_types")
    if not _string_list(instance_types) or any(
        item not in {"container", "virtual-machine"} for item in instance_types
    ):
        errors.append("policy.allowed_instance_types: unsupported or invalid instance type")
    if not _string_list(policy.get("allowed_workloads"), _WORKLOAD):
        errors.append("policy.allowed_workloads: expected unique workload identifiers")
    if not _resources_valid(policy.get("max_resources")):
        errors.append("policy.max_resources: invalid resource bounds")
    lease = policy.get("max_lease_seconds")
    if isinstance(lease, bool) or not isinstance(lease, int) or not 1 <= lease <= 86400:
        errors.append("policy.max_lease_seconds: expected integer from 1 to 86400")
    return errors


def admit_request(policy: Any, request: Any) -> dict[str, Any]:
    """Return a deterministic admission decision without performing side effects."""
    errors = validate_policy(policy)
    if errors:
        return {"decision": "invalid_policy", "side_effects": False, "reasons": errors}
    if not isinstance(request, dict) or set(request) != _REQUEST_FIELDS:
        return {
            "decision": "rejected",
            "side_effects": False,
            "reasons": ["request: fields do not match the version-1 contract"],
        }

    reasons: list[str] = []
    project = policy["disposable_project"]
    if not _identifier(request.get("project"), _IDENTIFIER) or request["project"] != project["name"]:
        reasons.append("project_not_operator_designated")
    if not isinstance(request.get("profile"), str) or request["profile"] not in policy["allowed_profiles"]:
        reasons.append("profile_not_allowlisted")
    fingerprint = request.get("image_fingerprint")
    if not isinstance(fingerprint, str) or not _SHA256.fullmatch(fingerprint):
        reasons.append("image_fingerprint_invalid")
    elif fingerprint not in policy["allowed_images"]:
        reasons.append("image_fingerprint_not_allowlisted")
    if request.get("instance_type") not in policy["allowed_instance_types"]:
        reasons.append("instance_type_not_allowlisted")
    workload = request.get("workload_id")
    if not _identifier(workload, _WORKLOAD) or workload not in policy["allowed_workloads"]:
        reasons.append("workload_not_allowlisted")
    resources = request.get("resources")
    if not _resources_valid(resources):
        reasons.append("resources_invalid")
    else:
        for name, requested in resources.items():
            if requested > policy["max_resources"][name]:
                reasons.append(f"resource_limit_exceeded:{name}")
    lease = request.get("lease_seconds")
    if isinstance(lease, bool) or not isinstance(lease, int) or not 1 <= lease <= policy["max_lease_seconds"]:
        reasons.append("lease_limit_exceeded")

    # The policy schema deliberately fixes enabled/designated to false. Even a
    # perfectly shaped request therefore cannot be admitted for live execution.
    # Invalid request data is distinct from a valid request denied by the
    # deliberately disabled, non-designated provider policy.
    if reasons:
        return {
            "decision": "rejected",
            "side_effects": False,
            "provider_id": policy["provider_id"],
            "reasons": reasons,
        }

    return {
        "decision": "blocked",
        "side_effects": False,
        "provider_id": policy["provider_id"],
        "reasons": ["live_provider_not_enabled_or_operator_designated"],
    }
