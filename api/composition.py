"""`api/`'s composition root — wires real adapters to the application core.

Per Increment 5's Expected Behavior item 1: a single, process-scoped
``InteractionRecordManagement`` and ``CredentialPort``/``AIProviderPort``
instance are constructed once; ``InteractionManagement`` is constructed per
active ``cycle_id`` as needed, not bound to one cycle for the process
lifetime. ``InteractionManagement``'s own constructor/signature is unchanged
from Increments 2-4.

Expansion 05 (Perplexity Integration) added a second, additive
``AIProviderPort`` adapter (``PerplexityProviderAdapter``) alongside the
existing OpenAI-only ``AIProviderAdapter``. The Provider Integration
Component effort's Increment A (2026-12) relocated construction of both
adapters, and the dispatch logic between them, into
``adapters/providers/service.py``: ``build_provider_dependencies`` is the
construction entry point, and ``ProviderService`` is the facade actually
wired into ``InteractionManagement``, replacing the former inline
``_ProviderRouter``. ``self.provider_adapter``/``self.perplexity_adapter``/
``self.perplexity_catalog`` stay exactly what they were (plain attributes on
``self``) so existing callers/tests that read or override them are
unaffected — ``ProviderService`` reads them live off ``self`` on every call,
so a test that swaps ``composition.provider_adapter`` for a fake before
calling ``initiate()`` still takes effect.
"""

from __future__ import annotations

from uuid import UUID

from adapters.credentials.fake import FakeCredentialAdapter
from adapters.credentials.select import real_credential_adapter
from adapters.persistence.adapter import PersistenceAdapter
from adapters.providers.contracts import ModelDescriptor
from adapters.providers.service import ProviderService, build_provider_dependencies
from core.interaction.operations import InteractionManagement
from core.ports.credentials import CredentialPort
from core.records.operations import InteractionRecordManagement

from api import config


class Composition:
    def __init__(self, credentials: CredentialPort | None = None) -> None:
        self.providers = config.load_providers()
        self.credentials = credentials if credentials is not None else self._default_credentials()
        self.persistence = PersistenceAdapter(config.db_path())
        dependencies = build_provider_dependencies(
            self.providers, self.credentials, config.perplexity_models_endpoint()
        )
        self.provider_adapter = dependencies.provider_adapter
        self.perplexity_catalog = dependencies.perplexity_catalog
        self.perplexity_adapter = dependencies.perplexity_adapter
        self._provider_service = ProviderService(self)
        self.records = InteractionRecordManagement(self.persistence)

    @staticmethod
    def _default_credentials() -> CredentialPort:
        if config.credentials_backend() == "fake":
            return FakeCredentialAdapter()
        return real_credential_adapter(config.keychain_service())

    def validate_credential(self, provider_id: str, secret: str) -> bool | None:
        """Validates `secret` against the real provider for `provider_id`.

        Returns True/False on a conclusive provider response, None when the
        attempt was inconclusive (any failure other than an auth-shaped
        rejection — a network error, a 5xx, Perplexity's own
        402/403/404 "model unavailable" cases, a misconfigured non-HTTPS
        endpoint), and None unconditionally for a provider_id with no real
        wire-compatible adapter (see `adapters.providers.service
        ._VALIDATABLE_PROVIDERS` — "anthropic"/"google", and any future
        provider_id not in that set, have a stored
        ProviderConfiguration/credential slot but no real execution path yet;
        probing them through the OpenAI wire shape would send a request
        their real API does not accept regardless of whether the stored
        secret is valid, which risks the exact false-invalid outcome this
        capability exists to avoid).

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
        return self._provider_service.validate_credential(provider_id, secret)

    def list_models(self) -> list[ModelDescriptor]:
        return self._provider_service.list_models()

    def interaction_management(self, cycle_id: UUID) -> InteractionManagement:
        # Cheap, stateless wiring over already-constructed adapters/mapping:
        # constructing one per call needs no caching to stay correct, and
        # avoids any shared mutable state between concurrently open cycles.
        return InteractionManagement(
            cycle_id,
            self._provider_service,
            self.credentials,
            self.records,
            self.providers,
        )
