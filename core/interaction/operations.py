"""InteractionManagement — coordinates AI interactions.

Public contract (InteractionInterface, per the Interfaces specification):
``initiate()``. ``_prepare_clean_interaction()``, ``_select_provider()``, and
``_assemble_record()`` are internal operations (per the Detailed Behavior
specification), not part of the module's public contract.

An instance is scoped to a single ``AIUsageCycle`` (the cycle whose records
it assembles into); multiple clean interactions may be initiated against the
same cycle, each isolated from residual state carried by the previous ones.
"""

import logging
from collections.abc import Mapping
from uuid import UUID

from core.interaction.models import (
    InteractionRequest,
    InteractionResult,
    InteractionTurn,
    ProviderConfiguration,
)
from core.ports.credentials import CredentialPort
from core.ports.provider import AIProviderPort, ProviderAuthenticationError
from core.records.models import InteractionRecord
from core.records.operations import InteractionRecordManagement

logger = logging.getLogger(__name__)


class InteractionManagement:
    def __init__(
        self,
        cycle_id: UUID,
        provider: AIProviderPort,
        credentials: CredentialPort,
        records: InteractionRecordManagement,
        providers: Mapping[str, ProviderConfiguration],
    ) -> None:
        self._cycle_id = cycle_id
        self._provider = provider
        self._credentials = credentials
        self._records = records
        self._providers = providers

    def initiate(self, request: InteractionRequest) -> InteractionRecord:
        clean_request = self._prepare_clean_interaction(request)
        configuration = self._select_provider(clean_request)
        try:
            result = self._provider.execute(clean_request)
        except ProviderAuthenticationError:
            # Opportunistic capture (Settings Refinement Expected Behavior
            # 4): a live interaction is itself informative about a stored
            # credential's validity, so Settings can reflect an auth
            # rejection without the user needing to revisit it there. This
            # does not change initiate()'s existing failure contract — the
            # exception still propagates to the caller unchanged, even if
            # this best-effort side effect itself fails (e.g. a credential
            # store write error): the real auth rejection the caller needs
            # must never be masked by a secondary failure in recording it.
            try:
                self._credentials.set_validation(configuration.credential_reference, False)
            except Exception:
                logger.warning(
                    "failed to record credential validation state for %r after an "
                    "auth rejection (side effect only; the original error still propagates)",
                    configuration.credential_reference,
                    exc_info=True,
                )
            raise
        return self._assemble_record(clean_request, result)

    def _prepare_clean_interaction(self, request: InteractionRequest) -> InteractionRequest:
        # The cycle's first interaction stays Clean (no inherited context);
        # every subsequent one in the same cycle inherits that cycle's prior
        # interactions, never another cycle's — list_by_cycle() is already
        # scoped to self._cycle_id, so isolation is a direct consequence of
        # that existing query, not a separate mechanism (Increment E).
        preceding = self._records.list_by_cycle(self._cycle_id)
        history = [
            InteractionTurn(input=record.request.input, output=record.result.output)
            for record in preceding
            # _assemble_record() (below) is the only production site that
            # constructs an InteractionRecord, and it only runs after
            # self._provider.execute() has already returned successfully —
            # a failed execute() raises and no record is ever persisted for
            # that attempt. So this write path (initiate()) never produces a
            # result=None record; a row with no result could still reach this
            # read path by some other means (direct persistence access, a
            # future write path), and is excluded the same way.
            if record.result is not None
        ]
        return request.model_copy(deep=True, update={"history": history})

    def _select_provider(self, request: InteractionRequest) -> ProviderConfiguration:
        # Fail-fast ahead of AIProviderPort.execute(): resolve the configured
        # provider and confirm its credential is retrievable before the provider
        # call is ever made (Increment 4 AC11/AC12). This is a validation-only
        # check: the resolved secret is not returned or passed on to execute()
        # (the Interfaces specification's execute(request) takes no credential
        # parameter) — AIProviderAdapter resolves it again itself via its own
        # injected CredentialPort (Increment 4's settled credential-delivery
        # decision), so it never needs to flow through this method's return value.
        try:
            configuration = self._providers[request.provider_id]
        except KeyError:
            raise KeyError(f"no ProviderConfiguration registered for {request.provider_id!r}")
        self._credentials.get(configuration.credential_reference)
        return configuration

    def _assemble_record(
        self, request: InteractionRequest, result: InteractionResult
    ) -> InteractionRecord:
        sequence = self._records._assign_sequence(self._cycle_id)
        record = InteractionRecord(
            cycle_id=self._cycle_id, sequence=sequence, request=request, result=result
        )
        self._records._register_interaction(record)
        return record
