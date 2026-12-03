"""`api/`'s composition root — wires real adapters to the application core.

Per Increment 5's Expected Behavior item 1: a single, process-scoped
``InteractionRecordManagement`` and ``CredentialPort``/``AIProviderPort``
instance are constructed once; ``InteractionManagement`` is constructed per
active ``cycle_id`` as needed, not bound to one cycle for the process
lifetime. ``InteractionManagement``'s own constructor/signature is unchanged
from Increments 2-4.

Expansion 05 (Perplexity Integration) adds a second, additive
``AIProviderPort`` adapter (``PerplexityProviderAdapter``) alongside the
existing OpenAI-only ``AIProviderAdapter``. ``self.provider_adapter`` stays
exactly what it was (the OpenAI adapter) so existing callers/tests that read
or override it are unaffected; ``_ProviderRouter`` is the thing actually
wired into ``InteractionManagement``, dispatching each request to
``self.perplexity_adapter`` when ``provider_id == "perplexity"`` and to
``self.provider_adapter`` otherwise — read live off ``self`` on every call,
so a test that swaps ``composition.provider_adapter`` for a fake before
calling ``initiate()`` still takes effect.
"""

from __future__ import annotations

from uuid import UUID

from adapters.credentials.fake import FakeCredentialAdapter
from adapters.credentials.select import real_credential_adapter
from adapters.persistence.adapter import PersistenceAdapter
from adapters.providers.adapter import (
    AIProviderAdapter,
    InsecureEndpointError,
    ProviderResponseError,
)
from adapters.providers.perplexity_adapter import PerplexityProviderAdapter
from adapters.providers.perplexity_catalog import PerplexityCatalogClient
from core.interaction.models import InteractionRequest, InteractionResult
from core.interaction.operations import InteractionManagement
from core.ports.credentials import CredentialPort
from core.ports.provider import AIProviderPort
from core.records.operations import InteractionRecordManagement

from api import config


class _ProviderRouter(AIProviderPort):
    """Dispatches to Composition's current provider_adapter/perplexity_adapter by provider_id."""

    def __init__(self, composition: Composition) -> None:
        self._composition = composition

    def execute(self, request: InteractionRequest) -> InteractionResult:
        if request.provider_id == "perplexity":
            return self._composition.perplexity_adapter.execute(request)
        return self._composition.provider_adapter.execute(request)


class Composition:
    def __init__(self, credentials: CredentialPort | None = None) -> None:
        self.providers = config.load_providers()
        self.credentials = credentials if credentials is not None else self._default_credentials()
        self.persistence = PersistenceAdapter(config.db_path())
        self.provider_adapter = AIProviderAdapter(self.providers, self.credentials)
        self.perplexity_catalog = PerplexityCatalogClient(
            self.providers, self.credentials, config.perplexity_models_endpoint()
        )
        self.perplexity_adapter = PerplexityProviderAdapter(
            self.providers, self.credentials, self.perplexity_catalog
        )
        self.records = InteractionRecordManagement(self.persistence)

    @staticmethod
    def _default_credentials() -> CredentialPort:
        if config.credentials_backend() == "fake":
            return FakeCredentialAdapter()
        return real_credential_adapter(config.keychain_service())

    # Providers with a real, wire-compatible AIProviderPort implementation
    # that validate_credential() can meaningfully probe. "openai" is the
    # only provider AIProviderAdapter's OpenAI Chat Completions wire shape
    # actually matches; "perplexity" has its own, equally real adapter.
    # "anthropic"/"google" (and any future provider_id not in this set) have
    # a stored ProviderConfiguration/credential slot but no real execution
    # path yet (AVAILABLE_MODELS never lists them — see
    # adapters/providers/catalog.py) — probing them through the OpenAI wire
    # shape would send a request their real API does not accept regardless
    # of whether the stored secret is valid, which risks the exact
    # false-invalid outcome this capability exists to avoid.
    _VALIDATABLE_PROVIDERS = frozenset({"openai", "perplexity"})

    def validate_credential(self, provider_id: str, secret: str) -> bool | None:
        """Validates `secret` against the real provider for `provider_id`.

        Returns True/False on a conclusive provider response, None when the
        attempt was inconclusive (any failure other than an auth-shaped
        rejection — a network error, a 5xx, Perplexity's own
        402/403/404 "model unavailable" cases, a misconfigured non-HTTPS
        endpoint), and None unconditionally for a provider_id with no real
        wire-compatible adapter (see _VALIDATABLE_PROVIDERS).

        A None here is a signal about THIS ONE validation attempt — it
        carries no instruction about a DIFFERENT, previously recorded
        outcome for the same reference. set_credential (api/handlers.py),
        the only caller today, leaves the just-cleared "never validated"
        state as-is on None — it never calls this to re-validate an
        already-recorded outcome. Per Settings Refinement Expected
        Behavior 6, a future caller that DOES re-validate the secret
        currently on record (e.g. a periodic re-check, if ever added) must
        leave that prior outcome unchanged on None, the same way
        core/interaction/operations.py's opportunistic capture records a
        rejection directly via set_validation rather than through this
        method. A caller that has just replaced the secret itself already
        clears the predecessor's outcome before calling this, precisely so
        a None here
        is never mistaken for "the old secret's state still applies."
        """
        if provider_id not in self._VALIDATABLE_PROVIDERS:
            return None
        try:
            if provider_id == "perplexity":
                return self.perplexity_adapter.validate_credential(secret)
            return self.provider_adapter.validate_credential(provider_id, secret)
        except (ProviderResponseError, InsecureEndpointError):
            return None

    def interaction_management(self, cycle_id: UUID) -> InteractionManagement:
        # Cheap, stateless wiring over already-constructed adapters/mapping:
        # constructing one per call needs no caching to stay correct, and
        # avoids any shared mutable state between concurrently open cycles.
        return InteractionManagement(
            cycle_id,
            _ProviderRouter(self),
            self.credentials,
            self.records,
            self.providers,
        )
