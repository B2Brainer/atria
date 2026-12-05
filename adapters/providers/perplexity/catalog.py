"""PerplexityCatalogClient — live, tier-aware model catalog + pricing for Perplexity.

Wraps ``GET {models_endpoint}`` against Perplexity's Orchestrator API,
authenticated via ``CredentialPort`` exactly like the chat-completions
adapter. The authenticated response is the source of truth for both model
availability (restricted to the configured account's usage tier) and
per-model pricing — unlike OpenAI, whose API returns neither, so
``adapters/providers/adapter.py`` must hardcode a static price table
instead. This client never invents a model id or a price: a model absent
from the live response, or an unreachable/unparseable catalog, is reported
as such to the caller, never silently substituted or guessed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

import httpx
from core.interaction.models import ProviderConfiguration
from core.ports.credentials import CredentialPort

from adapters.providers._openai_compatible import InsecureEndpointError, require_https_or_loopback

DEFAULT_TIMEOUT = 30.0


class PerplexityCatalogError(RuntimeError):
    """Raised when the live Perplexity model catalog cannot be retrieved or parsed."""


@dataclass(frozen=True)
class CatalogModel:
    model_id: str
    display_name: str
    pricing: tuple[Decimal, Decimal] | None


def _display_name(model_id: str) -> str:
    # Purely cosmetic: the catalog response has no dedicated display-name
    # field, and ModelDescriptor.display_name is never used for execution —
    # the trailing slug segment, title-cased (e.g. "perplexity/glm-5.3" ->
    # "Glm-5.3"), is a simple, documented convention, not a parsed identity.
    trailing = model_id.rsplit("/", 1)[-1]
    return trailing.title()


def _parse_pricing(entry: dict) -> tuple[Decimal, Decimal] | None:
    pricing = entry.get("pricing")
    if not isinstance(pricing, dict):
        return None
    try:
        return Decimal(str(pricing["input"])), Decimal(str(pricing["output"]))
    except (KeyError, TypeError, InvalidOperation):
        # A catalog entry with missing/malformed pricing yields no price for
        # that model, not a client-wide failure: other entries may still be
        # perfectly parseable.
        return None


class PerplexityCatalogClient:
    def __init__(
        self,
        providers: Mapping[str, ProviderConfiguration],
        credentials: CredentialPort,
        models_endpoint: str,
        timeout: float = DEFAULT_TIMEOUT,
        client: httpx.Client | None = None,
    ) -> None:
        self._providers = providers
        self._credentials = credentials
        self._models_endpoint = models_endpoint
        self._timeout = timeout
        self._client = client if client is not None else httpx.Client()

    def list_models(self) -> list[CatalogModel]:
        # Every error in this method is built INSIDE its except block but
        # raised OUTSIDE it (below), and every one of them is a
        # PerplexityCatalogError — never a bare KeyError/LookupError/
        # InsecureEndpointError. A single exception family is what lets both
        # this class's own callers (pricing_for()) and api/handlers.py's
        # list_models() catch exactly `PerplexityCatalogError` and treat any
        # catalog failure uniformly as "degrade, never raise further" — an
        # endpoint misconfiguration (e.g. an http:// override) must degrade
        # exactly like an unreachable/malformed catalog, not escape as a
        # different exception type and break that contract.
        error: PerplexityCatalogError | None = None
        try:
            configuration = self._providers["perplexity"]
        except KeyError:
            error = PerplexityCatalogError("no ProviderConfiguration registered for 'perplexity'")
        if error is not None:
            raise error

        try:
            secret = self._credentials.get(configuration.credential_reference)
        except LookupError:
            error = PerplexityCatalogError("no Perplexity credential is configured")
        if error is not None:
            raise error

        try:
            # Same Bearer-credential-over-plaintext risk as the
            # chat-completions adapter: enforced identically, before the
            # secret is ever placed in a header.
            require_https_or_loopback(self._models_endpoint, "perplexity")
        except InsecureEndpointError as exc:
            error = PerplexityCatalogError(str(exc))
        if error is not None:
            raise error

        headers = {"Authorization": f"Bearer {secret}"}
        # Every error below is built INSIDE its except block but raised
        # OUTSIDE it: httpx attaches the request (headers included) to its
        # own exceptions, and a JSON decode error's .doc (or a malformed-
        # entry TypeError raised from one) carries the raw response body —
        # chaining here (even via `from None`, which only suppresses
        # __cause__/traceback display, not __context__ itself) would put
        # the secret or the raw body on this exception's __context__.
        error: PerplexityCatalogError | None = None
        try:
            response = self._client.get(
                self._models_endpoint, headers=headers, timeout=self._timeout
            )
        except httpx.HTTPError as exc:
            error = PerplexityCatalogError(f"Perplexity catalog request failed: {exc}")
        if error is not None:
            raise error

        if not response.is_success:
            raise PerplexityCatalogError(
                f"Perplexity catalog request returned HTTP {response.status_code}"
            )

        payload = entries = None
        try:
            payload = response.json()
            entries = payload["data"]
            if not isinstance(entries, list):
                raise TypeError(f"expected a list for 'data', got {type(entries).__name__}")
        except (ValueError, KeyError, TypeError) as exc:
            error = PerplexityCatalogError(
                f"Perplexity catalog response could not be parsed: {exc}"
            )
        if error is not None:
            raise error

        models: list[CatalogModel] = []
        for entry in entries:
            model_id = None
            try:
                model_id = entry["id"]
                if not isinstance(model_id, str):
                    raise TypeError(f"expected a string model id, got {type(model_id).__name__}")
            except (KeyError, TypeError) as exc:
                error = PerplexityCatalogError(
                    f"Perplexity catalog entry missing a valid 'id': {exc}"
                )
            if error is not None:
                raise error
            models.append(
                CatalogModel(
                    model_id=model_id,
                    display_name=_display_name(model_id),
                    pricing=_parse_pricing(entry),
                )
            )
        return models

    def pricing_for(self, model_id: str) -> tuple[Decimal, Decimal] | None:
        # Never raises: a catalog failure or an unpriced/unlisted model both
        # mean "no price can be derived right now," matching the adapter's
        # own "never fabricate metrics" rule — the caller (an adapter's
        # _derive_metrics) treats both identically (ExecutionMetrics=None).
        try:
            models = self.list_models()
        except PerplexityCatalogError:
            return None
        for model in models:
            if model.model_id == model_id:
                return model.pricing
        return None
