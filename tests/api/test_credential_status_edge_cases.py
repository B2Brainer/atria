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


def test_repeated_status_reads_do_not_themselves_change_a_recorded_outcome(
    handlers, composition
):
    # Expected Behavior 6's "leaves the last known validation outcome
    # unchanged" on an inconclusive signal is scoped to a SINGLE secret:
    # re-querying status without an intervening Save must not flip an
    # already-recorded outcome. It is NOT scoped across a Replace, where
    # "the last known validation outcome" belongs to a secret that no
    # longer exists -- see the sibling test below (PR gate review finding)
    # for why a brand-new secret must not inherit its predecessor's mark.
    _stub_validate(composition, "openai", False)
    handlers.set_credential("openai", "bad-secret")
    assert handlers.get_credential_status("openai")["status"] == "invalid"

    # No new Save happened -- repeated status reads must not themselves
    # re-validate or otherwise change the recorded outcome.
    assert handlers.get_credential_status("openai")["status"] == "invalid"


def test_replace_with_inconclusive_validation_does_not_inherit_the_old_secrets_invalid_mark(
    handlers, composition
):
    # Review finding (PR gate, cross-family panel): a Replace whose own
    # validation is inconclusive must not display "Key invalid" for a
    # brand-new, never-rejected secret just because the SECRET IT REPLACED
    # had been marked invalid. set_credential clears any stale marker
    # before validating the new secret, so an inconclusive outcome here
    # defers to "never validated" (configured), not "invalid".
    _stub_validate(composition, "openai", False)
    handlers.set_credential("openai", "bad-secret")
    assert handlers.get_credential_status("openai")["status"] == "invalid"

    _stub_validate(composition, "openai", None)
    handlers.set_credential("openai", "another-secret")

    assert handlers.get_credential_status("openai")["status"] == "configured"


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


def test_set_credential_end_to_end_through_the_real_openai_adapter_on_a_401(
    handlers, composition
):
    # Review finding (PR gate): the other tests in this module stub
    # Composition.validate_credential entirely, never exercising the real
    # AIProviderAdapter.validate_credential -> send_request path through
    # Handlers.set_credential. This drives that full chain with a real
    # httpx.MockTransport response, independently of Composition's own
    # transport swap in the `composition` fixture.
    import httpx

    def _reject(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid api key"})

    with httpx.Client(transport=httpx.MockTransport(_reject)) as client:
        composition.provider_adapter._client = client

        handlers.set_credential("openai", "bad-real-secret")

        assert handlers.get_credential_status("openai")["status"] == "invalid"


def test_set_credential_end_to_end_through_the_real_openai_adapter_on_a_200(
    handlers, composition
):
    import httpx

    def _accept(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    with httpx.Client(transport=httpx.MockTransport(_accept)) as client:
        composition.provider_adapter._client = client

        handlers.set_credential("openai", "good-real-secret")

        assert handlers.get_credential_status("openai")["status"] == "configured"


def test_set_credential_skips_validation_entirely_for_a_provider_with_no_real_adapter(
    handlers, composition
):
    # Review finding (PR gate): anthropic/google have a stored
    # ProviderConfiguration/credential slot but no real, wire-compatible
    # AIProviderPort implementation -- probing them through the generic
    # OpenAI-shaped adapter would send a request their real API does not
    # accept regardless of secret validity, risking a false "invalid".
    # Composition.validate_credential must return None unconditionally for
    # these, never reaching the (here, deliberately-poisoned) transport.
    import httpx

    def _poison(request: httpx.Request) -> httpx.Response:
        raise AssertionError("validate_credential must not probe a non-validatable provider")

    with httpx.Client(transport=httpx.MockTransport(_poison)) as client:
        composition.provider_adapter._client = client

        handlers.set_credential("anthropic", "some-secret")

        assert handlers.get_credential_status("anthropic")["status"] == "configured"
