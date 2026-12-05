"""Acceptance criteria 5, 6, 7, 8: InteractionRecordManagement against a fake PersistencePort."""

from decimal import Decimal
from uuid import uuid4

import pytest
from core.interaction.models import (
    CostInfo,
    ExecutionMetrics,
    InteractionRequest,
    InteractionResult,
)
from core.records.models import InteractionRecord
from core.records.operations import InteractionRecordManagement
from tests.fakes import FakePersistencePort


def _request(model_id: str = "claude") -> InteractionRequest:
    return InteractionRequest(input="hi", provider_id="anthropic", model_id=model_id)


def _result(
    status: str = "success", cost: Decimal | None = Decimal("0.01")
) -> InteractionResult:
    return InteractionResult(
        output="hi",
        status=status,
        metrics=ExecutionMetrics(
            input_tokens=10,
            output_tokens=5,
            duration=1.5,
            cost=CostInfo(amount=cost, source="openai_static_table") if cost is not None else None,
        ),
    )


def test_register_interaction_saves_the_record_exactly_once():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    record = InteractionRecord(cycle_id=cycle_id, sequence=1, request=_request())

    records._register_interaction(record)

    # Asserting only end-state (get()/list_by_cycle()) still passes if save()
    # were called twice with the same record — the fake overwrites by id. The
    # call count is what actually proves "exactly once".
    assert persistence.save_calls == [record.id]
    assert persistence.get(record.id) == record
    assert len(persistence.list_by_cycle(cycle_id)) == 1


def test_get_returns_the_persisted_record():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request())
    persistence.save(record)

    assert records.get(record.id) == record


def test_list_by_cycle_returns_records_ordered_by_sequence_even_when_unordered():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    third = InteractionRecord(cycle_id=cycle_id, sequence=3, request=_request())
    first = InteractionRecord(cycle_id=cycle_id, sequence=1, request=_request())
    second = InteractionRecord(cycle_id=cycle_id, sequence=2, request=_request())
    persistence.save(third)
    persistence.save(first)
    persistence.save(second)

    result = records.list_by_cycle(cycle_id)

    assert [record.sequence for record in result] == [1, 2, 3]


def test_assign_sequence_is_strictly_increasing_within_a_cycle():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()

    first_sequence = records._assign_sequence(cycle_id)
    persistence.save(
        InteractionRecord(cycle_id=cycle_id, sequence=first_sequence, request=_request())
    )
    second_sequence = records._assign_sequence(cycle_id)
    persistence.save(
        InteractionRecord(cycle_id=cycle_id, sequence=second_sequence, request=_request())
    )
    third_sequence = records._assign_sequence(cycle_id)

    assert first_sequence == 1
    assert second_sequence == 2
    assert third_sequence == 3


def test_list_cycles_delegates_to_persistence_port():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_a, cycle_b = uuid4(), uuid4()
    persistence.save(InteractionRecord(cycle_id=cycle_a, sequence=1, request=_request()))
    persistence.save(InteractionRecord(cycle_id=cycle_b, sequence=1, request=_request()))

    assert set(records.list_cycles()) == {cycle_a, cycle_b}


def test_assign_sequence_is_scoped_per_cycle():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    other_cycle = uuid4()
    persistence.save(InteractionRecord(cycle_id=other_cycle, sequence=5, request=_request()))

    assert records._assign_sequence(uuid4()) == 1


def test_get_cycle_summary_aggregates_only_over_records_with_metrics():
    # AC1: a fixture with one record carrying result.metrics and one without
    # (pending) — sums only include the former, interaction_count includes both.
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    first = InteractionRecord(
        cycle_id=cycle_id,
        sequence=1,
        request=_request("claude"),
        result=_result(cost=Decimal("0.01")),
    )
    second = InteractionRecord(
        cycle_id=cycle_id,
        sequence=2,
        request=_request("gpt-4o"),
        result=None,
    )
    persistence.save(first)
    persistence.save(second)

    summary = records.get_cycle_summary(cycle_id)

    assert summary.cycle_id == cycle_id
    assert summary.models_used == ["claude", "gpt-4o"]
    assert summary.started_at == first.created_at
    assert summary.last_activity_at == second.created_at
    assert summary.total_duration == 1.5
    assert summary.total_input_tokens == 10
    assert summary.total_output_tokens == 5
    assert summary.total_cost == Decimal("0.01")
    assert summary.interaction_count == 2
    assert summary.interactions_with_unknown_cost == 1


def test_get_cycle_summary_preserves_tokens_and_duration_when_cost_is_unknown():
    # A record with metrics but no resolvable cost: tokens/duration still
    # aggregate; total_cost excludes it, and the unknown-cost counter tracks it.
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    priced = InteractionRecord(
        cycle_id=cycle_id,
        sequence=1,
        request=_request("claude"),
        result=_result(cost=Decimal("0.01")),
    )
    unpriced = InteractionRecord(
        cycle_id=cycle_id,
        sequence=2,
        request=_request("gpt-4o"),
        result=_result(cost=None),
    )
    persistence.save(priced)
    persistence.save(unpriced)

    summary = records.get_cycle_summary(cycle_id)

    assert summary.total_duration == 3.0
    assert summary.total_input_tokens == 20
    assert summary.total_output_tokens == 10
    assert summary.total_cost == Decimal("0.01")
    assert summary.interaction_count == 2
    assert summary.interactions_with_unknown_cost == 1


def test_get_cycle_summary_all_unknown_cost_reports_zero_with_full_unknown_count():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    first = InteractionRecord(
        cycle_id=cycle_id, sequence=1, request=_request("claude"), result=_result(cost=None)
    )
    second = InteractionRecord(
        cycle_id=cycle_id, sequence=2, request=_request("gpt-4o"), result=_result(cost=None)
    )
    persistence.save(first)
    persistence.save(second)

    summary = records.get_cycle_summary(cycle_id)

    assert summary.total_cost == Decimal("0")
    assert summary.interactions_with_unknown_cost == summary.interaction_count == 2


def test_get_cycle_summary_status_is_completed_when_latest_record_succeeded():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    persistence.save(
        InteractionRecord(cycle_id=cycle_id, sequence=1, request=_request(), result=None)
    )
    persistence.save(
        InteractionRecord(
            cycle_id=cycle_id, sequence=2, request=_request(), result=_result(status="success")
        )
    )

    assert records.get_cycle_summary(cycle_id).status == "completed"


def test_get_cycle_summary_status_is_in_progress_when_latest_record_is_pending():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    persistence.save(
        InteractionRecord(
            cycle_id=cycle_id, sequence=1, request=_request(), result=_result(status="success")
        )
    )
    persistence.save(
        InteractionRecord(cycle_id=cycle_id, sequence=2, request=_request(), result=None)
    )

    assert records.get_cycle_summary(cycle_id).status == "in_progress"


def test_get_cycle_summary_status_is_error_when_latest_record_denotes_an_error():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    persistence.save(
        InteractionRecord(
            cycle_id=cycle_id, sequence=1, request=_request(), result=_result(status="success")
        )
    )
    persistence.save(
        InteractionRecord(
            cycle_id=cycle_id, sequence=2, request=_request(), result=_result(status="error")
        )
    )

    assert records.get_cycle_summary(cycle_id).status == "error"


def test_get_cycle_summary_raises_for_a_cycle_with_no_records():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)

    with pytest.raises(LookupError):
        records.get_cycle_summary(uuid4())


def test_delete_cycle_delegates_to_persistence_port():
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_a, cycle_b = uuid4(), uuid4()
    persistence.save(InteractionRecord(cycle_id=cycle_a, sequence=1, request=_request()))
    persistence.save(InteractionRecord(cycle_id=cycle_b, sequence=1, request=_request()))

    records.delete_cycle(cycle_a)

    assert persistence.list_by_cycle(cycle_a) == []
    assert len(persistence.list_by_cycle(cycle_b)) == 1
