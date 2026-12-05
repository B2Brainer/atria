"""ProviderService — explicit provider registry and AIProviderPort facade.

Replaces `api/composition.py`'s former `_ProviderRouter`: a single facade,
constructed once, that resolves `request.provider_id` against an explicit
registry rather than an inline if/else. `build_provider_dependencies` is the
construction entry point `api/composition.py` calls instead of importing and
instantiating each provider-specific adapter/catalog class directly.

The registry maps a `provider_id` to the NAME of the attribute on `source`
that holds its current implementation, not to a captured instance: every
call re-reads `getattr(source, attribute_name)` live, exactly as
`_ProviderRouter` read `self._composition.provider_adapter`/
`self._composition.perplexity_adapter` live on every call. This preserves a
test's ability to swap `composition.provider_adapter`/`.perplexity_adapter`
for a fake after construction and have it take effect on the next call —
`ProviderService` depends only on a `_ProviderSource`-shaped object (a
`Protocol`, not an import of `api.composition.Composition`), so this module
stays unaware of `api/`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol

from core.interaction.models import InteractionRequest, InteractionResult, ProviderConfiguration
from core.ports.credentials import CredentialPort
from core.ports.provider import AIProviderPort

from adapters.providers._openai_compatible import InsecureEndpointError, ProviderResponseError
from adapters.providers.catalog import ModelDescriptor, list_available_models
from adapters.providers.openai.adapter import AIProviderAdapter
from adapters.providers.perplexity.adapter import PerplexityProviderAdapter
from adapters.providers.perplexity.catalog import PerplexityCatalogClient

__all__ = ["ProviderService", "ProviderDependencies", "build_provider_dependencies"]

# provider_id -> the _ProviderSource attribute holding its current
# AIProviderPort implementation. An unregistered provider_id (not a key
# here) fails lookup before any HTTP traffic is sent -- never an implicit
# fallback to another registered provider.
_PROVIDER_ATTRIBUTES: Mapping[str, str] = {
    "openai": "provider_adapter",
    "perplexity": "perplexity_adapter",
}

# Providers with a real, wire-compatible AIProviderPort implementation that
# validate_credential() can meaningfully probe. See api/composition.py's
# prior _VALIDATABLE_PROVIDERS docstring for the full rationale (a
# provider_id with a stored ProviderConfiguration/credential slot but no
# real execution path yet must not be probed through either wire shape).
_VALIDATABLE_PROVIDERS = frozenset({"openai", "perplexity"})


class _ProviderSource(Protocol):
    """Structural shape `ProviderService` reads live, never imported from `api/`."""

    provider_adapter: AIProviderAdapter
    perplexity_adapter: PerplexityProviderAdapter
    perplexity_catalog: PerplexityCatalogClient


class ProviderService(AIProviderPort):
    def __init__(self, source: _ProviderSource) -> None:
        self._source = source

    def execute(self, request: InteractionRequest) -> InteractionResult:
        provider = self._resolve(request.provider_id)
        return provider.execute(request)

    def validate_credential(self, provider_id: str, secret: str) -> bool | None:
        if provider_id not in _VALIDATABLE_PROVIDERS:
            return None
        provider = self._resolve(provider_id)
        try:
            if provider_id == "perplexity":
                return provider.validate_credential(secret)
            return provider.validate_credential(provider_id, secret)
        except (ProviderResponseError, InsecureEndpointError):
            return None

    def list_models(self) -> list[ModelDescriptor]:
        return list_available_models(self._source.perplexity_catalog)

    def _resolve(self, provider_id: str) -> AIProviderPort:
        try:
            attribute = _PROVIDER_ATTRIBUTES[provider_id]
        except KeyError:
            raise KeyError(
                f"no provider implementation registered for {provider_id!r}"
            ) from None
        return getattr(self._source, attribute)


@dataclass
class ProviderDependencies:
    """The construction result `api/composition.py` unpacks onto itself.

    Each of the three HTTPX clients constructed here has a single,
    identifiable owner (this object) and an explicit close path (`close()`)
    — no client is left with no reachable code path that could close it.
    Wiring `close()` into the running desktop app's own shutdown sequence is
    left for a later increment, matching that no such path exists today for
    the adapters this reorganizes.
    """

    provider_adapter: AIProviderAdapter
    perplexity_catalog: PerplexityCatalogClient
    perplexity_adapter: PerplexityProviderAdapter

    def close(self) -> None:
        self.provider_adapter._client.close()
        self.perplexity_catalog._client.close()
        self.perplexity_adapter._client.close()


def build_provider_dependencies(
    providers: Mapping[str, ProviderConfiguration],
    credentials: CredentialPort,
    perplexity_models_endpoint: str,
) -> ProviderDependencies:
    provider_adapter = AIProviderAdapter(providers, credentials)
    perplexity_catalog = PerplexityCatalogClient(providers, credentials, perplexity_models_endpoint)
    perplexity_adapter = PerplexityProviderAdapter(providers, credentials, perplexity_catalog)
    return ProviderDependencies(
        provider_adapter=provider_adapter,
        perplexity_catalog=perplexity_catalog,
        perplexity_adapter=perplexity_adapter,
    )
