"""Provider Integration Component, Increment A: AC4, AC5, AC12.

AC4/AC5: an unregistered provider_id raises before any traffic is sent, with
no silent fallback to a registered provider. AC12: the construction entry
point's returned dependencies have a single, explicit close path that closes
every constructed HTTPX client exactly once.
"""

from __future__ import annotations

import httpx
import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from adapters.providers.service import ProviderService, build_provider_dependencies
from core.interaction.models import InteractionRequest, ProviderConfiguration


class _UntouchableAttribute:
    """A descriptor that fails the moment it is READ, not just called.

    _resolve()'s KeyError must come from the provider_id dict lookup alone —
    before any `getattr(self._source, attribute)` is reached. A plain
    instance attribute only proves the provider's `execute()` was never
    called; it would still pass if something touched the attribute itself
    (e.g. to inspect it) without calling a method on it. This descriptor
    makes any attribute ACCESS itself the failure, which is the stronger
    guarantee Expected Behavior 1 actually requires.
    """

    def __get__(self, instance, owner):
        raise AssertionError(
            "must not access a provider attribute for an unregistered provider_id"
        )


class _Source:
    provider_adapter = _UntouchableAttribute()
    perplexity_adapter = _UntouchableAttribute()
    perplexity_catalog = None


def _request(provider_id: str) -> InteractionRequest:
    return InteractionRequest(input="hi", provider_id=provider_id, model_id="whatever")


def test_execute_with_an_unregistered_provider_raises_before_any_provider_is_touched():
    service = ProviderService(_Source())

    with pytest.raises(KeyError):
        service.execute(_request("anthropic"))


def test_validate_credential_with_an_unregistered_provider_returns_none_without_probing():
    service = ProviderService(_Source())

    assert service.validate_credential("anthropic", "secret") is None


def test_build_provider_dependencies_close_closes_every_constructed_client():
    providers = {
        "openai": ProviderConfiguration(
            provider_id="openai",
            endpoint="https://example.invalid/v1/chat/completions",
            credential_reference="openai.api_key",
        ),
        "perplexity": ProviderConfiguration(
            provider_id="perplexity",
            endpoint="https://example.invalid/v1/chat/completions",
            credential_reference="perplexity.api_key",
        ),
    }
    dependencies = build_provider_dependencies(
        providers, FakeCredentialAdapter(), "https://example.invalid/v1/models"
    )
    clients = (
        dependencies.provider_adapter._client,
        dependencies.perplexity_catalog._client,
        dependencies.perplexity_adapter._client,
    )
    assert all(isinstance(client, httpx.Client) for client in clients)
    assert all(not client.is_closed for client in clients)

    dependencies.close()

    assert all(client.is_closed for client in clients)
