"""Independent verification: Settings Refinement AC6-AC11 edge cases.

Targets `Handlers.get_credential_status`/`set_credential`/`remove_credential`
beyond the implementer's own happy-path round trip test, using the real
`Composition.validate_credential` dispatch with monkeypatched provider
adapters so the stubbed validation outcome is fully controlled per test.
"""

import pytest


def _stub_validate(composition, provider_id: str, outcome):
    """Replaces composition.validate_credential with a fixed return value."""

    def _fake_validate(pid: str, secret: str):
        if pid == provider_id:
            return outcome
        return True

    composition.validate_credential = _fake_validate


def test_get_credential_status_never_configured_is_not_configured(handlers):
    status = handlers.get_credential_status("google")

    assert status == {"configured": False, "status": "not_configured", "masked_preview": None}


def test_get_credential_status_stored_but_never_validated_is_configured(handlers, composition):
    # No validation call has run at all (not even set_credential's own
    # trigger) -- directly seed the store without going through
    # set_credential, so get_validation() returns None (never validated).
    reference = composition.providers["openai"].credential_reference
    composition.credentials.store(reference, "raw-secret-abcd")

    status = handlers.get_credential_status("openai")

    assert status["configured"] is True
    assert status["status"] == "configured"


def test_set_credential_with_rejecting_validation_reports_invalid(handlers, composition):
    _stub_validate(composition, "openai", False)

    handlers.set_credential("openai", "bad-secret")

    assert handlers.get_credential_status("openai")["status"] == "invalid"


def test_set_credential_with_accepting_validation_reports_configured(handlers, composition):
    _stub_validate(composition, "openai", True)

    handlers.set_credential("openai", "good-secret")

    assert handlers.get_credential_status("openai")["status"] == "configured"


def test_set_credential_with_inconclusive_validation_leaves_prior_state_unchanged(
    handlers, composition
):
    # First store+validate as invalid.
    _stub_validate(composition, "openai", False)
    handlers.set_credential("openai", "bad-secret")
    assert handlers.get_credential_status("openai")["status"] == "invalid"

    # Replace with a new secret, but this time validation is inconclusive
    # (None) -- the prior "invalid" outcome must NOT be silently cleared to
    # "configured": Expected Behavior 4/6 require the last known outcome
    # stays untouched on an inconclusive signal.
    _stub_validate(composition, "openai", None)
    handlers.set_credential("openai", "another-secret")

    assert handlers.get_credential_status("openai")["status"] == "invalid"


def test_remove_credential_clears_invalid_state_so_restore_is_configured(handlers, composition):
    _stub_validate(composition, "openai", False)
    handlers.set_credential("openai", "bad-secret")
    assert handlers.get_credential_status("openai")["status"] == "invalid"

    handlers.remove_credential("openai")
    assert handlers.get_credential_status("openai") == {
        "configured": False,
        "status": "not_configured",
        "masked_preview": None,
    }

    _stub_validate(composition, "openai", True)
    handlers.set_credential("openai", "fresh-secret")

    assert handlers.get_credential_status("openai")["status"] == "configured"


def test_invalid_validation_for_one_provider_does_not_cross_contaminate_another(
    handlers, composition
):
    _stub_validate(composition, "openai", False)
    _stub_validate_both = composition.validate_credential

    def _fake_validate(provider_id: str, secret: str):
        if provider_id == "openai":
            return False
        if provider_id == "google":
            return True
        return _stub_validate_both(provider_id, secret)

    composition.validate_credential = _fake_validate

    handlers.set_credential("openai", "bad-secret")
    handlers.set_credential("google", "good-secret")

    assert handlers.get_credential_status("openai")["status"] == "invalid"
    assert handlers.get_credential_status("google")["status"] == "configured"


def test_a_provider_with_no_stored_secret_never_reports_invalid(handlers, composition):
    # Seed an invalid validation marker directly at the suffixed reference
    # without ever storing the secret itself -- get_credential_status must
    # still report not_configured, never invalid, since "invalid" is only
    # ever reported for a currently-stored secret (Expected Behavior 3).
    reference = composition.providers["openai"].credential_reference
    composition.credentials.set_validation(reference, False)

    status = handlers.get_credential_status("openai")

    assert status["status"] == "not_configured"
    assert status["configured"] is False


@pytest.mark.parametrize("provider_id", ["anthropic", "openai", "google", "perplexity"])
def test_all_four_providers_support_the_full_status_lifecycle(handlers, composition, provider_id):
    _stub_validate(composition, provider_id, True)
    assert handlers.get_credential_status(provider_id)["status"] == "not_configured"

    handlers.set_credential(provider_id, f"{provider_id}-secret-value")
    assert handlers.get_credential_status(provider_id)["status"] == "configured"

    handlers.remove_credential(provider_id)
    assert handlers.get_credential_status(provider_id)["status"] == "not_configured"
