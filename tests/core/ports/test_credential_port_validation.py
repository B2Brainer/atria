"""Independent verification: CredentialPort's validation-outcome extension.

Exercises `get_validation`/`set_validation`/`clear_validation` directly
against the concrete base-class implementation (via FakeCredentialAdapter),
not only indirectly through `api/handlers.py` — Settings Refinement AC6-AC11,
Expected Behavior 5.
"""

from adapters.credentials.fake import FakeCredentialAdapter
from core.ports.credentials import CredentialNotFoundError


def test_get_validation_is_none_when_never_validated():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")

    assert adapter.get_validation("openai.api_key") is None


def test_set_validation_true_then_get_validation_round_trips():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")

    adapter.set_validation("openai.api_key", True)

    assert adapter.get_validation("openai.api_key") is True


def test_set_validation_false_then_get_validation_round_trips():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")

    adapter.set_validation("openai.api_key", False)

    assert adapter.get_validation("openai.api_key") is False


def test_clear_validation_is_a_no_op_when_nothing_was_ever_recorded():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")

    adapter.clear_validation("openai.api_key")  # must not raise

    assert adapter.get_validation("openai.api_key") is None


def test_clear_validation_removes_a_previously_recorded_outcome():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")
    adapter.set_validation("openai.api_key", False)

    adapter.clear_validation("openai.api_key")

    assert adapter.get_validation("openai.api_key") is None


def test_validation_state_is_isolated_per_reference():
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret-a")
    adapter.store("perplexity.api_key", "secret-b")

    adapter.set_validation("openai.api_key", False)
    adapter.set_validation("perplexity.api_key", True)

    assert adapter.get_validation("openai.api_key") is False
    assert adapter.get_validation("perplexity.api_key") is True


def test_validation_does_not_leak_into_the_underlying_secret_store():
    # The validation marker must live under a *derived* reference, never
    # overwrite or shadow the secret itself.
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")

    adapter.set_validation("openai.api_key", False)

    assert adapter.get("openai.api_key") == "secret"


def test_deleting_the_secret_does_not_implicitly_clear_validation():
    # CredentialPort.delete() is the low-level primitive; api/handlers.py's
    # remove_credential is the one responsible for calling clear_validation
    # explicitly (Expected Behavior 5). The base class's `delete` itself does
    # not cascade -- confirming this clarifies the division of responsibility
    # and guards against a future accidental refactor assuming it does.
    adapter = FakeCredentialAdapter()
    adapter.store("openai.api_key", "secret")
    adapter.set_validation("openai.api_key", False)

    adapter.delete("openai.api_key")

    assert adapter.get_validation("openai.api_key") is False


def test_get_validation_propagates_storage_errors_other_than_not_found():
    # A CredentialNotFoundError on the suffixed reference is swallowed to
    # None; a different CredentialPort failure must not be.
    class _FlakyAdapter(FakeCredentialAdapter):
        def get(self, reference):
            if reference.endswith(".validation"):
                raise RuntimeError("boom")
            return super().get(reference)

    adapter = _FlakyAdapter()
    adapter.store("openai.api_key", "secret")

    import pytest

    with pytest.raises(RuntimeError):
        adapter.get_validation("openai.api_key")


def test_get_validation_raises_not_found_variant_is_caught_correctly():
    adapter = FakeCredentialAdapter()
    # No store() call at all for the base reference or its .validation twin.
    assert adapter.get_validation("never-stored") is None
    with __import__("pytest").raises(CredentialNotFoundError):
        adapter.get("never-stored")
