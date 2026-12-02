"""Schema and fixture regression tests for the IES v1 runtime contract."""
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "schemas" / "runtime" / "v1"
FIXTURE_DIR = ROOT / "tests" / "runtime_contract" / "fixtures"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validator(name):
    schema = load_json(SCHEMA_DIR / name)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=FormatChecker())


def test_all_contract_schemas_are_valid_json_schema():
    for path in SCHEMA_DIR.glob("*.schema.json"):
        Draft202012Validator.check_schema(load_json(path))


def test_capabilities_valid_fixture_is_accepted():
    validator("capabilities.schema.json").validate(
        load_json(FIXTURE_DIR / "capabilities-valid.json")
    )


def test_unknown_capability_state_is_rejected():
    instance = load_json(FIXTURE_DIR / "capabilities-invalid-unknown-state.json")
    errors = list(validator("capabilities.schema.json").iter_errors(instance))
    assert errors


def test_operation_request_valid_fixture_is_accepted():
    validator("operation-request.schema.json").validate(
        load_json(FIXTURE_DIR / "operation-request-valid.json")
    )


def test_operation_request_without_idempotency_key_is_rejected():
    instance = load_json(
        FIXTURE_DIR / "operation-request-invalid-no-idempotency.json"
    )
    errors = list(validator("operation-request.schema.json").iter_errors(instance))
    assert errors


def test_contract_is_explicitly_fail_closed():
    schema = load_json(SCHEMA_DIR / "capabilities.schema.json")
    states = schema["properties"]["capabilities"]["items"]["properties"]["state"]["enum"]
    assert "unknown" in states
    assert "enabled" not in states


def test_operation_allowlist_excludes_host_mutation():
    schema = load_json(SCHEMA_DIR / "operation-request.schema.json")
    operations = schema["properties"]["operation_id"]["enum"]
    assert "instances.create" in operations
    assert "host.execute" not in operations
    assert "host.reconfigure" not in operations


def test_operation_response_resolves_evidence_schema_and_readback_fixture():
    schemas = [load_json(path) for path in SCHEMA_DIR.glob("*.schema.json")]
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas
    )
    response_schema = load_json(SCHEMA_DIR / "operation-response.schema.json")
    validator = Draft202012Validator(
        response_schema, registry=registry, format_checker=FormatChecker()
    )
    validator.validate(load_json(FIXTURE_DIR / "operation-response-valid.json"))


def test_additive_minor_response_fields_are_accepted():
    instance = load_json(FIXTURE_DIR / "capabilities-valid.json")
    instance["provider_extension"] = {"maintenance_window": "advisory"}
    instance["capabilities"][0]["provider_metadata"] = {"backend": "local"}
    validator("capabilities.schema.json").validate(instance)


def test_successful_operation_response_requires_evidence():
    schemas = [load_json(path) for path in SCHEMA_DIR.glob("*.schema.json")]
    registry = Registry().with_resources(
        (schema["$id"], Resource.from_contents(schema)) for schema in schemas
    )
    response_schema = load_json(SCHEMA_DIR / "operation-response.schema.json")
    response_validator = Draft202012Validator(response_schema, registry=registry)
    invalid = {
        "contract_version": "1.0.0",
        "request_id": "550e8400-e29b-41d4-a716-446655440000",
        "operation_id": "instances.create",
        "state": "succeeded",
    }
    assert list(response_validator.iter_errors(invalid))


def test_transport_security_requirements_are_encoded_in_schema():
    schema = load_json(SCHEMA_DIR / "runtime-descriptor.schema.json")
    transports = schema["properties"]["transports"]["items"]
    assert len(transports["allOf"]) == 2
    assert transports["allOf"][0]["then"]["properties"]["tls_required"]["const"] is True
    assert transports["allOf"][1]["then"]["properties"]["peer_credentials_required"]["const"] is True
