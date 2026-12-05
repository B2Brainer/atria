"""Independent verification: InteractionManagement.initiate()'s opportunistic
validation capture (Settings Refinement Expected Behavior 4, AC10).

Exercises the real `core.interaction.operations.InteractionManagement`
against a real `AIProviderAdapter` wired to an `httpx.MockTransport`, so the
full chain (HTTP 401/403 -> ProviderAuthRejectedError -> ProviderAuthenticationError
-> CredentialPort.set_validation) is proven end to end, not just mocked at
the port boundary.
"""

from uuid import uuid4

import httpx
import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from adapters.providers.openai.adapter import AIProviderAdapter, ProviderResponseError
from core.interaction.models import InteractionRequest, ProviderConfiguration
from core.interaction.operations import InteractionManagement
from core.records.operations import InteractionRecordManagement
from tests.fakes import FakePersistencePort

_PROVIDERS = {
    "openai": ProviderConfiguration(
        provider_id="openai",
        endpoint="https://example.invalid/v1/chat/completions",
        credential_reference="openai.api_key",
    )
}


def _management(transport_handler) -> tuple[InteractionManagement, FakeCredentialAdapter]:
    credentials = FakeCredentialAdapter()
    credentials.store("openai.api_key", "some-secret")
    client = httpx.Client(transport=httpx.MockTransport(transport_handler))
    provider = AIProviderAdapter(_PROVIDERS, credentials, client=client)
    records = InteractionRecordManagement(FakePersistencePort())
    management = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)
    return management, credentials


def _request() -> InteractionRequest:
    return InteractionRequest(input="hi", provider_id="openai", model_id="gpt-4o-mini")


def test_a_401_response_marks_the_credential_invalid_and_still_propagates():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid api key"})

    management, credentials = _management(_handler)

    with pytest.raises(ProviderResponseError):
        management.initiate(_request())

    assert credentials.get_validation("openai.api_key") is False


def test_a_403_response_marks_the_credential_invalid_and_still_propagates():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"error": "forbidden"})

    management, credentials = _management(_handler)

    with pytest.raises(ProviderResponseError):
        management.initiate(_request())

    assert credentials.get_validation("openai.api_key") is False


def test_a_500_response_does_not_touch_validation_state_and_still_propagates():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal error")

    management, credentials = _management(_handler)

    with pytest.raises(ProviderResponseError):
        management.initiate(_request())

    assert credentials.get_validation("openai.api_key") is None


def test_a_500_response_leaves_a_prior_valid_marker_unchanged():
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal error")

    management, credentials = _management(_handler)
    credentials.set_validation("openai.api_key", True)

    with pytest.raises(ProviderResponseError):
        management.initiate(_request())

    assert credentials.get_validation("openai.api_key") is True


def test_a_network_error_does_not_touch_validation_state():
    def _handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    management, credentials = _management(_handler)

    with pytest.raises(ProviderResponseError):
        management.initiate(_request())

    assert credentials.get_validation("openai.api_key") is None
