from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "validate-config.yml"


def test_fsa_owned_validators_are_canonical_control_plane_only():
    content = WORKFLOW.read_text(encoding="utf-8")
    assert "run_fsa_validators: ${{ steps.fsa.outputs.run_fsa_validators }}" in content
    assert 'GITHUB_REPOSITORY:-' in content
    assert '"Interested-Deving-1896/fork-sync-all"' in content
    assert "FSA-managed consumer" in content
    assert "FSA-owned validators run centrally" in content
    assert "if: needs.fsa-check.outputs.run_fsa_validators == 'true'" in content


def test_consumer_generic_test_inventory_is_not_assumed():
    content = WORKFLOW.read_text(encoding="utf-8")
    assert "Detect Python test inventory" in content
    assert "steps.test-inventory.outputs.available == 'true'" in content
    assert "Detect config YAML inventory" in content
    assert "steps.config-inventory.outputs.available == 'true'" in content


def test_vouch_check_has_scoped_github_token_fallback():
    workflow = ROOT / ".github" / "workflows" / "vouch-check-pr.yml"
    text = workflow.read_text(encoding="utf-8")
    assert "secrets.SYNC_TOKEN || github.token" in text
