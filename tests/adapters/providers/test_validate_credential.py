"""Independent verification: AC12 -- the provider adapters' validate_credential().

No existing test in the implementer's own suite exercised
`AIProviderAdapter.validate_credential` / `PerplexityProviderAdapter.
validate_credential` / `_openai_compatible.validate_credential` directly;
this file closes that gap.
"""

import httpx
import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from adapters.providers.openai.adapter import AIProviderAdapter, ProviderResponseError
from adapters.providers.perplexity.adapter import PerplexityProviderAdapter
from adapters.providers.perplexity.catalog import PerplexityCatalogClient
from core.interaction.models import ProviderConfiguration

_OPENAI_PROVIDERS = {
    "openai": ProviderConfiguration(
        provider_id="openai",
        endpoint="https://example.invalid/v1/chat/completions",
        credential_reference="openai.api_key",
    )
}

_PERPLEXITY_PROVIDERS = {
    "perplexity": ProviderConfiguration(
        provider_id="perplexity",
        endpoint="https://example.invalid/v1/chat/completions",
        credential_reference="perplexity.api_key",
    )
}


def _openai_adapter(handler) -> AIProviderAdapter:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return AIProviderAdapter(_OPENAI_PROVIDERS, FakeCredentialAdapter(), client=client)


def _perplexity_adapter(handler) -> PerplexityProviderAdapter:
    client = httpx.Client(transport=httpx.MockTransport(handler))
    credentials = FakeCredentialAdapter()
    catalog = PerplexityCatalogClient(
        _PERPLEXITY_PROVIDERS, credentials, "https://example.invalid/v1/models"
    )
    return PerplexityProviderAdapter(_PERPLEXITY_PROVIDERS, credentials, catalog, client=client)


def test_openai_validate_credential_true_on_success():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    adapter = _openai_adapter(_handler)

    assert adapter.validate_credential("openai", "a-secret") is True


def test_openai_validate_credential_false_on_401():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key"})

    adapter = _openai_adapter(_handler)

    assert adapter.validate_credential("openai", "a-secret") is False


def test_openai_validate_credential_false_on_403():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": "forbidden"})

    adapter = _openai_adapter(_handler)

    assert adapter.validate_credential("openai", "a-secret") is False


def test_openai_validate_credential_raises_provider_response_error_on_500():
    # AC12/Expected Behavior 6: a non-auth-shaped failure must NOT be
    # swallowed into False -- it propagates as the existing
    # ProviderResponseError so the caller (Composition.validate_credential)
    # can distinguish "rejected" from "inconclusive".
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal error")

    adapter = _openai_adapter(_handler)

    with pytest.raises(ProviderResponseError):
        adapter.validate_credential("openai", "a-secret")


def test_openai_validate_credential_raises_provider_response_error_on_network_failure():
    def _handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused")

    adapter = _openai_adapter(_handler)

    with pytest.raises(ProviderResponseError):
        adapter.validate_credential("openai", "a-secret")


def test_openai_validate_credential_introduces_no_new_exception_type():
    # Static-inspection half of AC12: only ProviderResponseError (and its
    # ProviderAuthRejectedError subclass) are raised -- no bespoke
    # validation-only exception type exists in the module.
    import adapters.providers._openai_compatible as module

    assert not hasattr(module, "ValidationError")
    assert not hasattr(module, "CredentialValidationError")


def test_perplexity_validate_credential_true_on_success():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    adapter = _perplexity_adapter(_handler)

    assert adapter.validate_credential("a-secret") is True


def test_perplexity_validate_credential_false_on_401():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "bad key"})

    adapter = _perplexity_adapter(_handler)

    assert adapter.validate_credential("a-secret") is False


def test_perplexity_validate_credential_raises_on_404_model_unavailable():
    # Perplexity's 404 is a model-unavailable signal, not an auth rejection
    # (module docstring) -- must stay inconclusive (raise), not False.
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, text="model not found")

    adapter = _perplexity_adapter(_handler)

    with pytest.raises(ProviderResponseError):
        adapter.validate_credential("a-secret")
