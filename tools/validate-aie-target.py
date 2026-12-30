#!/usr/bin/env python3
"""Validate AIE target descriptors using only the Python standard library."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
EXECUTION_MODES = {"native", "cross_compiled", "emulated", "virtual_machine"}
TOP_LEVEL = {
    "schema_version", "target_id", "os", "architecture", "abi", "libc",
    "userspace", "execution_mode", "required_capabilities", "resources",
    "image_format_preferences", "provenance",
}
SHA40_OR_64 = re.compile(r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
CAPABILITY = re.compile(r"^[a-z0-9][a-z0-9._:-]*$")
ARCH_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


def _object(value: Any, field: str, required: set[str], allowed: set[str], errors: list[str]) -> dict:
    if not isinstance(value, dict):
        errors.append(f"{field}: expected an object")
        return {}
    missing = sorted(required - value.keys())
    extra = sorted(value.keys() - allowed)
    if missing:
        errors.append(f"{field}: missing required fields: {', '.join(missing)}")
    if extra:
        errors.append(f"{field}: unknown fields: {', '.join(extra)}")
    return value


def _string(value: Any, field: str, errors: list[str], *, pattern=None, maximum=512) -> None:
    if not isinstance(value, str) or not value or len(value) > maximum:
        errors.append(f"{field}: expected a non-empty string of at most {maximum} characters")
    elif pattern is not None and not pattern.fullmatch(value):
        errors.append(f"{field}: invalid format")


def validate_target(data: Any) -> list[str]:
    errors: list[str] = []
    target = _object(data, "target", TOP_LEVEL - {"image_format_preferences"}, TOP_LEVEL, errors)
    version = target.get("schema_version")
    if version != SCHEMA_VERSION or isinstance(version, bool):
        errors.append("schema_version: expected integer 1")

    _string(target.get("target_id"), "target_id", errors, pattern=IDENTIFIER, maximum=128)
    os_data = _object(target.get("os"), "os", {"id", "version"}, {"id", "version"}, errors)
    _string(os_data.get("id"), "os.id", errors, pattern=IDENTIFIER, maximum=64)
    _string(os_data.get("version"), "os.version", errors, maximum=64)
    _string(target.get("architecture"), "architecture", errors, pattern=ARCH_TOKEN, maximum=64)
    _string(target.get("abi"), "abi", errors, pattern=ARCH_TOKEN, maximum=64)

    libc = _object(target.get("libc"), "libc", {"name"}, {"name", "version"}, errors)
    _string(libc.get("name"), "libc.name", errors, maximum=64)
    if "version" in libc:
        _string(libc["version"], "libc.version", errors, maximum=64)

    userspace = _object(target.get("userspace"), "userspace", {"provider", "id"},
                        {"provider", "id", "revision"}, errors)
    _string(userspace.get("provider"), "userspace.provider", errors, maximum=128)
    _string(userspace.get("id"), "userspace.id", errors, maximum=128)
    if "revision" in userspace:
        _string(userspace["revision"], "userspace.revision", errors, maximum=128)

    if not isinstance(target.get("execution_mode"), str) or target["execution_mode"] not in EXECUTION_MODES:
        errors.append("execution_mode: unsupported or missing execution mode")

    capabilities = target.get("required_capabilities")
    if not isinstance(capabilities, list) or any(not isinstance(x, str) for x in capabilities):
        errors.append("required_capabilities: expected an array of strings")
    else:
        for index, item in enumerate(capabilities):
            _string(item, f"required_capabilities[{index}]", errors, pattern=CAPABILITY, maximum=128)
        if len(capabilities) != len(set(capabilities)):
            errors.append("required_capabilities: duplicate entries are not allowed")

    resources = _object(target.get("resources"), "resources",
                        {"cpu", "memory_mib", "disk_gib"}, {"cpu", "memory_mib", "disk_gib"}, errors)
    for name, minimum, maximum in (
        ("cpu", 1, 256), ("memory_mib", 256, 1048576), ("disk_gib", 1, 65536)
    ):
        value = resources.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
            errors.append(f"resources.{name}: expected an integer in [{minimum}, {maximum}]")

    if "image_format_preferences" in target:
        formats = target["image_format_preferences"]
        if (not isinstance(formats, list) or
                any(not isinstance(item, str) or not item or len(item) > 128 for item in formats)):
            errors.append("image_format_preferences: expected an array of non-empty strings")
        elif len(formats) != len(set(formats)):
            errors.append("image_format_preferences: duplicate entries are not allowed")

    provenance = _object(target.get("provenance"), "provenance",
                         {"source_repository", "source_commit", "source_digest"},
                         {"source_repository", "source_commit", "source_digest"}, errors)
    _string(provenance.get("source_repository"), "provenance.source_repository", errors, maximum=512)
    _string(provenance.get("source_commit"), "provenance.source_commit", errors,
            pattern=SHA40_OR_64, maximum=64)
    _string(provenance.get("source_digest"), "provenance.source_digest", errors,
            pattern=SHA256, maximum=71)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("descriptor", type=Path, help="JSON target descriptor")
    args = parser.parse_args()
    try:
        with args.descriptor.open(encoding="utf-8") as stream:
            data = json.load(stream)
    except (OSError, json.JSONDecodeError) as exc:
        print(f"invalid descriptor: {exc}", file=sys.stderr)
        return 2
    errors = validate_target(data)
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("AIE target descriptor: valid")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
