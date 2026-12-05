"""InteractionRecordManagement — manages interaction records independently of providers.

Public contract (RecordInterface, per the Interfaces specification): ``get()``
and ``list_by_cycle()``, plus ``list_cycles()`` (Increment 5 — the one
narrowly justified addition enumerating every cycle with persisted records,
for desktop conversation-history discovery). ``_assign_sequence()``,
``_register_interaction()``, and ``_reconstruct_conversation()`` are internal
collaboration operations (per the Detailed Behavior specification) used by
this component and by ``InteractionManagement``; they are not part of the
module's public contract.
"""

from decimal import Decimal
from uuid import UUID

from core.ports.persistence import PersistencePort
from core.records.models import CycleSummary, InteractionRecord


class InteractionRecordManagement:
    def __init__(self, persistence: PersistencePort) -> None:
        self._persistence = persistence

    def _assign_sequence(self, cycle_id: UUID) -> int:
        existing = self._persistence.list_by_cycle(cycle_id)
        if not existing:
            return 1
        return max(record.sequence for record in existing) + 1

    def _register_interaction(self, record: InteractionRecord) -> None:
        self._persistence.save(record)

    def get(self, record_id: UUID) -> InteractionRecord:
        return self._persistence.get(record_id)

    def list_by_cycle(self, cycle_id: UUID) -> list[InteractionRecord]:
        records = self._persistence.list_by_cycle(cycle_id)
        return self._reconstruct_conversation(records)

    def list_cycles(self) -> list[UUID]:
        return self._persistence.list_cycles()

    def get_cycle_summary(self, cycle_id: UUID) -> CycleSummary:
        records = self.list_by_cycle(cycle_id)
        if not records:
            raise LookupError(f"no records for cycle {cycle_id}")

        models_used: list[str] = []
        for record in records:
            if record.request.model_id not in models_used:
                models_used.append(record.request.model_id)

        total_duration = 0.0
        total_input_tokens = 0
        total_output_tokens = 0
        total_cost = Decimal("0")
        interactions_with_unknown_cost = 0
        for record in records:
            metrics = record.result.metrics if record.result else None
            if metrics is None:
                interactions_with_unknown_cost += 1
                continue
            if metrics.duration is not None:
                total_duration += metrics.duration
            if metrics.input_tokens is not None:
                total_input_tokens += metrics.input_tokens
            if metrics.output_tokens is not None:
                total_output_tokens += metrics.output_tokens
            if metrics.cost is not None:
                total_cost += metrics.cost.amount
            else:
                interactions_with_unknown_cost += 1

        latest = records[-1]
        if latest.result is None:
            status = "in_progress"
        elif latest.result.status == "success":
            status = "completed"
        else:
            status = "error"

        return CycleSummary(
            cycle_id=cycle_id,
            models_used=models_used,
            status=status,
            started_at=records[0].created_at,
            last_activity_at=latest.created_at,
            total_duration=total_duration,
            total_input_tokens=total_input_tokens,
            total_output_tokens=total_output_tokens,
            total_cost=total_cost,
            interaction_count=len(records),
            interactions_with_unknown_cost=interactions_with_unknown_cost,
        )

    def delete_cycle(self, cycle_id: UUID) -> None:
        self._persistence.delete_cycle(cycle_id)

    def _reconstruct_conversation(
        self, records: list[InteractionRecord]
    ) -> list[InteractionRecord]:
        return sorted(records, key=lambda record: record.sequence)
