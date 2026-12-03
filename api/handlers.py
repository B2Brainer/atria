"""The ten operations `api/` exposes over the JSON-RPC transport.

Per Increment 5 Scope/Expected Behavior: `initiate`, `get`, `list_by_cycle`,
and `list_cycles` delegate to the established `core/` operations without
altering their input/output shape (beyond `initiate`'s added `cycle_id`
sibling parameter). `get_cycle_summary` and `delete_cycle` (Increment 15)
are the same thin-delegation pattern, over `InteractionRecordManagement`'s
own `get_cycle_summary`/`delete_cycle`. `set_credential`, `get_credential_status`, and
`remove_credential` are thin wrappers around the already-established
`CredentialPort` (`store()`/`get()`/`delete()`) — no new `core/ports/`
contract is introduced to support them. `list_models` (added in the AI
Model Selection increment) is a thin, static, non-credentialed read over
`adapters/providers/catalog.py`'s `AVAILABLE_MODELS`, also with no new
`core/ports/` contract. Every handler returns a JSON-safe
dict (via Pydantic's own `model_dump_json()`, round-tripped through
`json.loads()` to preserve `Decimal`/`UUID`/`datetime` fidelity exactly as
`adapters/persistence/adapter.py` already does) or raises — callers never see
a partially-serialized result.

No handler ever returns, logs, or raises an exception containing a resolved
secret value: `get_credential_status` may call the established
`CredentialPort.get()` internally to determine configured/not-configured and
derive a masked preview, but the retrieved secret itself never leaves this
module in a response, a masked form notwithstanding.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import TYPE_CHECKING, Any
from uuid import UUID

from adapters.providers.catalog import AVAILABLE_MODELS, ModelDescriptor
from adapters.providers.perplexity_catalog import PerplexityCatalogError
from core.interaction.models import InteractionRequest

if TYPE_CHECKING:
    # Type-only: Composition is never referenced at runtime below (only as
    # this annotation, deferred by `from __future__ import annotations`).
    # A real top-level import would make importing this module require the
    # platform-specific real credential adapter api.composition itself wires
    # by default (adapters/credentials/select.py) — which a module that only
    # needs OPERATIONS/dispatch_table (e.g. a test) has no reason to pull in.
    from api.composition import Composition

_UNMASKED_SUFFIX_LENGTH = 4


def _to_json(model) -> dict:
    return json.loads(model.model_dump_json())


def _mask(secret: str) -> str:
    if len(secret) <= _UNMASKED_SUFFIX_LENGTH:
        return "*" * len(secret)
    return f"{'*' * (len(secret) - _UNMASKED_SUFFIX_LENGTH)}{secret[-_UNMASKED_SUFFIX_LENGTH:]}"


class Handlers:
    def __init__(self, composition: Composition) -> None:
        self._composition = composition

    def initiate(self, request: dict, cycle_id: str) -> dict:
        interaction_request = InteractionRequest(**request)
        management = self._composition.interaction_management(UUID(cycle_id))
        record = management.initiate(interaction_request)
        return _to_json(record)

    def get(self, record_id: str) -> dict:
        record = self._composition.records.get(UUID(record_id))
        return _to_json(record)

    def list_by_cycle(self, cycle_id: str) -> list[dict]:
        records = self._composition.records.list_by_cycle(UUID(cycle_id))
        return [_to_json(record) for record in records]

    def list_cycles(self) -> list[str]:
        return [str(cycle_id) for cycle_id in self._composition.records.list_cycles()]

    def get_cycle_summary(self, cycle_id: str) -> dict:
        summary = self._composition.records.get_cycle_summary(UUID(cycle_id))
        return _to_json(summary)

    def delete_cycle(self, cycle_id: str) -> dict:
        self._composition.records.delete_cycle(UUID(cycle_id))
        return {"success": True}

    def list_models(self) -> list[dict]:
        # Static, non-credentialed OpenAI catalog read (unchanged), merged
        # with a freshly-fetched, tier-aware Perplexity catalog when a
        # Perplexity credential is configured. A missing credential or a
        # live-fetch failure degrades to "OpenAI only" — this call never
        # raises on that account, preserving its existing no-argument,
        # always-succeeds contract for callers only interested in OpenAI's
        # static entry.
        models = list(AVAILABLE_MODELS)
        try:
            perplexity_models = self._composition.perplexity_catalog.list_models()
        except PerplexityCatalogError:
            perplexity_models = []
        models.extend(
            ModelDescriptor(
                provider_id="perplexity",
                model_id=model.model_id,
                display_name=model.display_name,
                context_window=None,
            )
            for model in perplexity_models
        )
        return [_to_json(model) for model in models]

    def set_credential(self, provider_id: str, secret: str) -> dict:
        reference = self._provider_credential_reference(provider_id)
        self._composition.credentials.store(reference, secret)
        # A new secret has no known rejection yet: clear any validation
        # marker the PRIOR secret left behind before validating the new one.
        # Without this, a Replace whose own validation outcome is
        # inconclusive (None) would silently inherit the old secret's
        # "invalid" marker and display "Key invalid" for a brand-new,
        # never-rejected key (review finding, Settings Refinement PR gate).
        self._composition.credentials.clear_validation(reference)
        # Validate immediately so the very next get_credential_status call
        # reflects the outcome without a further round trip (Settings
        # Refinement Expected Behavior 4). An inconclusive outcome (None)
        # leaves the just-cleared (i.e. "never validated") state as-is.
        outcome = self._composition.validate_credential(provider_id, secret)
        if outcome is not None:
            self._composition.credentials.set_validation(reference, outcome)
        return {"success": True}

    def get_credential_status(self, provider_id: str) -> dict:
        reference = self._provider_credential_reference(provider_id)
        try:
            secret = self._composition.credentials.get(reference)
        except LookupError:
            return {"configured": False, "status": "not_configured", "masked_preview": None}
        validation = self._composition.credentials.get_validation(reference)
        status = "invalid" if validation is False else "configured"
        return {"configured": True, "status": status, "masked_preview": _mask(secret)}

    def remove_credential(self, provider_id: str) -> dict:
        reference = self._provider_credential_reference(provider_id)
        try:
            self._composition.credentials.delete(reference)
        except LookupError:
            pass  # Already absent: removal is idempotent from the caller's perspective.
        self._composition.credentials.clear_validation(reference)
        return {"success": True}

    def _provider_credential_reference(self, provider_id: str) -> str:
        try:
            return self._composition.providers[provider_id].credential_reference
        except KeyError:
            raise KeyError(f"no ProviderConfiguration registered for {provider_id!r}") from None


OPERATIONS = (
    "initiate",
    "get",
    "list_by_cycle",
    "list_cycles",
    "get_cycle_summary",
    "delete_cycle",
    "list_models",
    "set_credential",
    "get_credential_status",
    "remove_credential",
)


def dispatch_table(handlers: Handlers) -> dict[str, Callable[..., Any]]:
    # The single source of truth for "which bound method answers which RPC
    # method name" — OPERATIONS alone, never a second, independently
    # maintained literal (api/__main__.py and tests previously each kept
    # their own copy, which could silently drift from this list).
    return {name: getattr(handlers, name) for name in OPERATIONS}
