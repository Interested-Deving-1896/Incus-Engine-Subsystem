#!/usr/bin/env python3
"""Produce a side-effect-free AIE plan from a target and provider capability manifest."""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
VALIDATOR_SPEC = importlib.util.spec_from_file_location(
    "validate_aie_target", ROOT / "tools" / "validate-aie-target.py"
)
VALIDATOR = importlib.util.module_from_spec(VALIDATOR_SPEC)
VALIDATOR_SPEC.loader.exec_module(VALIDATOR)

PROVIDER_FIELDS = {"schema_version", "provider_id", "environments"}
ENV_FIELDS = {
    "environment_id", "environment_revision", "environment_digest", "os_id", "os_version", "architecture", "abi", "libc",
    "userspace_provider", "userspace_id", "capabilities", "execution_modes",
    "max_resources", "image_formats", "availability",
}
RESOURCE_LIMITS = {
    "cpu": (1, 256),
    "memory_mib": (256, 1048576),
    "disk_gib": (1, 65536),
}


def validate_provider(provider: Any) -> list[str]:
    errors = []
    if not isinstance(provider, dict):
        return ["provider: expected an object"]
    extra = sorted(provider.keys() - PROVIDER_FIELDS)
    missing = sorted(PROVIDER_FIELDS - provider.keys())
    if extra:
        errors.append(f"provider: unknown fields: {', '.join(extra)}")
    if missing:
        errors.append(f"provider: missing fields: {', '.join(missing)}")
    if provider.get("schema_version") != 1 or isinstance(provider.get("schema_version"), bool):
        errors.append("provider.schema_version: expected integer 1")
    if not isinstance(provider.get("provider_id"), str) or not provider["provider_id"]:
        errors.append("provider.provider_id: expected a non-empty string")
    environments = provider.get("environments")
    if not isinstance(environments, list):
        errors.append("provider.environments: expected an array")
        return errors
    seen = set()
    for index, env in enumerate(environments):
        prefix = f"provider.environments[{index}]"
        if not isinstance(env, dict):
            errors.append(f"{prefix}: expected an object")
            continue
        extra = sorted(env.keys() - ENV_FIELDS)
        missing = sorted(ENV_FIELDS - env.keys())
        if extra:
            errors.append(f"{prefix}: unknown fields: {', '.join(extra)}")
        if missing:
            errors.append(f"{prefix}: missing fields: {', '.join(missing)}")
        env_id = env.get("environment_id")
        if not isinstance(env_id, str) or not env_id:
            errors.append(f"{prefix}.environment_id: expected a non-empty string")
        elif env_id in seen:
            errors.append(f"{prefix}.environment_id: duplicate identifier")
        else:
            seen.add(env_id)
        for key in ("os_id", "os_version", "architecture", "abi", "libc",
                    "userspace_provider", "userspace_id", "availability"):
            if not isinstance(env.get(key), str) or not env[key]:
                errors.append(f"{prefix}.{key}: expected a non-empty string")
        revision = env.get("environment_revision")
        if not isinstance(revision, str) or not VALIDATOR.SHA40_OR_64.fullmatch(revision):
            errors.append(f"{prefix}.environment_revision: expected a full immutable Git object ID")
        digest = env.get("environment_digest")
        if not isinstance(digest, str) or not VALIDATOR.SHA256.fullmatch(digest):
            errors.append(f"{prefix}.environment_digest: expected a SHA-256 digest")
        for key in ("capabilities", "execution_modes", "image_formats"):
            values = env.get(key)
            if not isinstance(values, list) or any(not isinstance(v, str) or not v for v in values):
                errors.append(f"{prefix}.{key}: expected an array of non-empty strings")
            elif len(values) != len(set(values)):
                errors.append(f"{prefix}.{key}: duplicate entries are not allowed")
        if not isinstance(env.get("availability"), str) or env["availability"] not in {"available", "unavailable"}:
            errors.append(f"{prefix}.availability: expected available or unavailable")
        resources = env.get("max_resources")
        if not isinstance(resources, dict) or set(resources) != set(RESOURCE_LIMITS):
            errors.append(f"{prefix}.max_resources: expected cpu, memory_mib and disk_gib")
        else:
            for name, (minimum, maximum) in RESOURCE_LIMITS.items():
                value = resources.get(name)
                if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
                    errors.append(f"{prefix}.max_resources.{name}: outside allowed range")
    return errors


def plan_target(target: Any, provider: Any) -> dict:
    target_errors = VALIDATOR.validate_target(target)
    provider_errors = validate_provider(provider)
    if target_errors or provider_errors:
        return {
            "decision": "invalid",
            "side_effects": False,
            "reasons": [*(f"target: {e}" for e in target_errors),
                        *(f"provider: {e}" for e in provider_errors)],
        }

    wanted = target
    matches = [env for env in provider["environments"]
               if env["os_id"] == wanted["os"]["id"]
               and env["os_version"] == wanted["os"]["version"]
               and env["architecture"] == wanted["architecture"]
               and env["abi"] == wanted["abi"]
               and env["libc"] == wanted["libc"]["name"]
               and env["userspace_provider"] == wanted["userspace"]["provider"]
               and env["userspace_id"] == wanted["userspace"]["id"]]

    base = {
        "side_effects": False,
        "provider_id": provider["provider_id"],
        "target_id": wanted["target_id"],
        "source_commit": wanted["provenance"]["source_commit"],
        "source_digest": wanted["provenance"]["source_digest"],
    }
    if not matches:
        return {**base, "decision": "unavailable",
                "reasons": ["no_matching_verified_environment"]}

    evaluations = []
    for env in matches:
        reasons = []
        if env["availability"] != "available":
            reasons.append("environment_not_available")
        missing = sorted(set(wanted["required_capabilities"]) - set(env["capabilities"]))
        if missing:
            reasons.append("missing_capabilities:" + ",".join(missing))
        if wanted["execution_mode"] not in env["execution_modes"]:
            reasons.append("execution_mode_not_supported")
        for name, requested in wanted["resources"].items():
            if requested > env["max_resources"][name]:
                reasons.append(f"resource_limit_exceeded:{name}")
        preferences = wanted.get("image_format_preferences", [])
        if not env["image_formats"] or (preferences and not set(preferences).intersection(env["image_formats"])):
            reasons.append("no_compatible_image_format")
        evaluations.append((env, reasons))

    ready = [(env, reasons) for env, reasons in evaluations if not reasons]
    if ready:
        env, _ = ready[0]
        return {**base, "decision": "ready", "environment_id": env["environment_id"],
                "environment_revision": env["environment_revision"],
                "environment_digest": env["environment_digest"],
                "execution_mode": wanted["execution_mode"], "reasons": []}

    available = [(env, reasons) for env, reasons in evaluations
                 if env["availability"] == "available"]
    env, reasons = (available or evaluations)[0]
    decision = "unsupported" if available else "unavailable"
    return {**base, "decision": decision, "environment_id": env["environment_id"],
            "environment_revision": env["environment_revision"],
            "environment_digest": env["environment_digest"], "reasons": reasons}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--capabilities", type=Path, required=True)
    args = parser.parse_args()
    try:
        target = json.loads(args.target.read_text(encoding="utf-8"))
        provider = json.loads(args.capabilities.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"decision": "invalid", "side_effects": False,
                          "reasons": [f"input_error:{exc}"]}), file=sys.stdout)
        return 2
    result = plan_target(target, provider)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["decision"] == "ready" else (3 if result["decision"] == "unavailable" else 1)


if __name__ == "__main__":
    raise SystemExit(main())
