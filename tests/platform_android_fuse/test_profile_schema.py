import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).parent
SCHEMA = ROOT.parents[1] / "schemas/platform/android-fuse/v1/profile.schema.json"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_schema_is_valid():
    Draft202012Validator.check_schema(load_json(SCHEMA))


def test_valid_tradefed_fixture():
    schema = load_json(SCHEMA)
    fixture = load_json(ROOT / "fixtures/aosp-tradefed-cas-fuse.json")
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(fixture))
    assert not errors, [error.message for error in errors]


def test_invalid_ordinary_app_and_passthrough_fixture_is_rejected():
    schema = load_json(SCHEMA)
    fixture = load_json(ROOT / "fixtures/invalid-ordinary-app-passthrough.json")
    errors = list(Draft202012Validator(schema, format_checker=FormatChecker()).iter_errors(fixture))
    assert errors
