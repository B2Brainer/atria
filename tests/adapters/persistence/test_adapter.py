import os
import stat
import sys
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from adapters.persistence.adapter import PersistenceAdapter
from core.interaction.models import (
    CostInfo,
    ExecutionMetrics,
    InteractionRequest,
    InteractionResult,
)
from core.records.models import InteractionRecord
from sqlalchemy import create_engine, text
from sqlalchemy.exc import NoResultFound


def _request() -> InteractionRequest:
    return InteractionRequest(
        input="hello", provider_id="openai", model_id="gpt-x", parameters={"temperature": 0.2}
    )


def _result(cost: Decimal = Decimal("1.230")) -> InteractionResult:
    return InteractionResult(
        output="hi there",
        status="success",
        metrics=ExecutionMetrics(
            input_tokens=10,
            output_tokens=5,
            duration=0.5,
            cost=CostInfo(amount=cost, source="openai_static_table"),
        ),
    )


def test_round_trip_with_result_and_metrics(adapter):
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=_result())
    adapter.save(record)

    retrieved = adapter.get(record.id)

    assert retrieved == record


def test_round_trip_without_result(adapter):
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=None)
    adapter.save(record)

    retrieved = adapter.get(record.id)

    assert retrieved.result is None
    assert retrieved == record


def test_round_trip_with_result_present_metrics_absent(adapter):
    result = InteractionResult(output="hi there", status="success", metrics=None)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=result)
    adapter.save(record)

    retrieved = adapter.get(record.id)

    assert retrieved.result is not None
    assert retrieved.result.metrics is None


def test_list_by_cycle_filters_and_returns_empty_for_unknown_cycle(adapter):
    cycle_a, cycle_b = uuid4(), uuid4()
    record_a1 = InteractionRecord(cycle_id=cycle_a, sequence=1, request=_request())
    record_a2 = InteractionRecord(cycle_id=cycle_a, sequence=2, request=_request())
    record_b1 = InteractionRecord(cycle_id=cycle_b, sequence=1, request=_request())
    for record in (record_a1, record_a2, record_b1):
        adapter.save(record)

    records_a = adapter.list_by_cycle(cycle_a)

    assert {r.id for r in records_a} == {record_a1.id, record_a2.id}
    assert adapter.list_by_cycle(uuid4()) == []


def test_get_raises_for_unknown_record_id(adapter):
    with pytest.raises(NoResultFound):
        adapter.get(uuid4())


def test_save_twice_with_same_id_upserts_not_duplicates(adapter):
    cycle_id = uuid4()
    record = InteractionRecord(cycle_id=cycle_id, sequence=1, request=_request(), result=None)
    adapter.save(record)

    updated = record.model_copy(update={"result": _result()})
    adapter.save(updated)

    assert adapter.get(record.id).result is not None
    assert len(adapter.list_by_cycle(cycle_id)) == 1


def test_fresh_database_migration_establishes_applied_version(db_path):
    PersistenceAdapter(db_path)

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0001"


def test_construction_against_fresh_database_requires_no_manual_migration(db_path):
    adapter = PersistenceAdapter(db_path)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request())

    adapter.save(record)

    assert adapter.get(record.id) == record


def test_database_file_is_restricted_to_owner_permissions(db_path):
    PersistenceAdapter(db_path)

    if sys.platform == "win32":
        # Increment A: POSIX mode bits have no NTFS equivalent; the adapter
        # deliberately no-ops os.chmod there (adapters/persistence/adapter.py
        # _restrict_permissions) rather than mask a non-restriction as one.
        return
    mode = stat.S_IMODE(os.stat(db_path).st_mode)
    assert mode == 0o600


def test_in_memory_database_migrates_the_same_connection_the_adapter_uses():
    # Regression: migrations must run against PersistenceAdapter's own
    # connection, not a second engine built from a "sqlite:///:memory:" URL
    # string — two such engines would each open their own, unrelated
    # in-memory database, leaving save()/get() hitting an unmigrated one.
    adapter = PersistenceAdapter(":memory:")
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request())

    adapter.save(record)

    assert adapter.get(record.id) == record


def test_durability_across_adapter_recreation(db_path):
    first = PersistenceAdapter(db_path)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=_result())
    first.save(record)
    del first

    second = PersistenceAdapter(db_path)
    assert second.get(record.id) == record


def test_pre_increment_row_with_no_history_key_deserializes_through_the_real_adapter(db_path):
    # AC7: a record persisted before Increment E has no "history" key in its
    # stored JSON payload at all — simulate that by inserting the row's raw
    # JSON directly (bypassing InteractionRequest, which would add the key),
    # then read it back through the real adapter's deserialization path, not
    # a direct Pydantic model_validate() shortcut.
    import json
    from uuid import uuid4 as _uuid4

    from adapters.persistence.models import InteractionRecordRow
    from sqlalchemy.orm import Session

    adapter = PersistenceAdapter(db_path)
    record_id = _uuid4()
    cycle_id = _uuid4()
    pre_increment_payload = {
        "id": str(record_id),
        "cycle_id": str(cycle_id),
        "sequence": 1,
        "request": {
            "input": "hello",
            "provider_id": "anthropic",
            "model_id": "claude",
            "parameters": {},
        },
        "result": None,
        "created_at": "2026-01-01T00:00:00+00:00",
    }
    with Session(adapter._engine) as session:
        session.add(
            InteractionRecordRow(
                id=str(record_id),
                cycle_id=str(cycle_id),
                sequence=1,
                payload=json.dumps(pre_increment_payload),
            )
        )
        session.commit()

    retrieved = adapter.get(record_id)

    assert retrieved.request.history == []


def test_nonempty_history_survives_a_real_save_and_get_round_trip(adapter):
    # Review finding r1-2/r1-3/r1-5: prove request.history, when nonempty,
    # round-trips through the real PersistenceAdapter's save()/get() (which
    # serialize/deserialize via record.model_dump_json()/model_validate_json()
    # over the full InteractionRecord tree), not just through
    # FakePersistencePort.
    from core.interaction.models import InteractionTurn

    request = InteractionRequest(
        input="second",
        provider_id="openai",
        model_id="gpt-x",
        history=[InteractionTurn(input="first", output="first answer")],
    )
    record = InteractionRecord(cycle_id=uuid4(), sequence=2, request=request, result=_result())
    adapter.save(record)

    retrieved = adapter.get(record.id)

    assert retrieved.request.history == [InteractionTurn(input="first", output="first answer")]


def test_cycle_continues_with_inherited_context_after_simulated_application_restart(db_path):
    # Increment E AC5/AC6: a cycle of several interactions, persisted via the
    # real SQLite adapter, is retrieved in correct sequence order, and an
    # interaction initiated after a simulated restart (a fresh adapter/manager
    # instance over the same database file) still inherits that cycle's
    # pre-restart history.
    from core.interaction.models import ProviderConfiguration
    from core.interaction.operations import InteractionManagement
    from core.records.operations import InteractionRecordManagement
    from tests.fakes import FakeAIProviderPort, FakeCredentialPort

    cycle_id = uuid4()
    providers = {
        "anthropic": ProviderConfiguration(
            provider_id="anthropic",
            endpoint="https://example.invalid/v1/complete",
            credential_reference="anthropic",
        )
    }

    first_adapter = PersistenceAdapter(db_path)
    first_records = InteractionRecordManagement(first_adapter)
    first_provider = FakeAIProviderPort(InteractionResult(output="first answer", status="success"))
    first_session = InteractionManagement(
        cycle_id, first_provider, FakeCredentialPort(), first_records, providers
    )
    first_session.initiate(
        InteractionRequest(input="first", provider_id="anthropic", model_id="claude")
    )
    del first_adapter, first_records, first_session

    # Simulated restart: a brand-new adapter/manager instance over the same file.
    second_adapter = PersistenceAdapter(db_path)
    second_records = InteractionRecordManagement(second_adapter)
    second_provider = FakeAIProviderPort(
        InteractionResult(output="second answer", status="success")
    )
    second_session = InteractionManagement(
        cycle_id, second_provider, FakeCredentialPort(), second_records, providers
    )

    second_session.initiate(
        InteractionRequest(input="second", provider_id="anthropic", model_id="claude")
    )

    assert len(second_provider.received_requests[0].history) == 1
    assert second_provider.received_requests[0].history[0].input == "first"
    assert second_provider.received_requests[0].history[0].output == "first answer"

    retrieved = second_records.list_by_cycle(cycle_id)
    assert [record.sequence for record in retrieved] == [1, 2]
    assert [record.request.input for record in retrieved] == ["first", "second"]


def test_decimal_cost_round_trips_without_precision_loss(adapter):
    cost = Decimal("12.345")
    record = InteractionRecord(
        cycle_id=uuid4(), sequence=1, request=_request(), result=_result(cost=cost)
    )
    adapter.save(record)

    retrieved = adapter.get(record.id)

    assert retrieved.result.metrics.cost.amount == cost
    assert str(retrieved.result.metrics.cost.amount) == str(cost)


def test_legacy_bare_decimal_cost_round_trips_as_historical_unrecorded(adapter):
    # A record persisted before this increment serialized `cost` as a bare
    # Decimal-as-string, not a CostInfo object. Write that exact legacy shape
    # directly (bypassing today's ExecutionMetrics, which would already wrap
    # it) to prove a pre-increment row is still readable.
    record_id = uuid4()
    cycle_id = uuid4()
    legacy_payload = (
        '{"id": "%s", "cycle_id": "%s", "sequence": 1, '
        '"request": {"input": "hello", "provider_id": "openai", "model_id": "gpt-x", '
        '"parameters": {}, "history": []}, '
        '"result": {"output": "hi there", "status": "success", '
        '"metrics": {"input_tokens": 10, "output_tokens": 5, "duration": 0.5, "cost": "1.230"}}, '
        '"created_at": "2026-01-01T00:00:00Z"}'
    ) % (record_id, cycle_id)
    with adapter._engine.begin() as connection:  # noqa: SLF001 - direct legacy-row setup
        connection.execute(
            text(
                "INSERT INTO interaction_records (id, cycle_id, sequence, payload) "
                "VALUES (:id, :cycle_id, :sequence, :payload)"
            ),
            {
                "id": str(record_id),
                "cycle_id": str(cycle_id),
                "sequence": 1,
                "payload": legacy_payload,
            },
        )

    retrieved = adapter.get(record_id)

    assert retrieved.result.metrics.cost == CostInfo(
        amount=Decimal("1.230"), source="historical_unrecorded"
    )
    assert retrieved.result.metrics.cost.input_price_per_million is None
    assert retrieved.result.metrics.cost.output_price_per_million is None


def test_future_migration_is_discovered_and_applied_automatically_preserving_data(
    tmp_path, db_path
):
    migrations_root = tmp_path / "migrations"
    migrations_root.mkdir()
    versions_dir = migrations_root / "versions"
    versions_dir.mkdir()

    env_source = (
        (
            __import__("pathlib").Path(__file__).resolve().parents[3]
            / "adapters"
            / "persistence"
            / "migrations"
            / "env.py"
        )
        .read_text()
    )
    (migrations_root / "env.py").write_text(env_source)

    v1_source = (
        (
            __import__("pathlib").Path(__file__).resolve().parents[3]
            / "adapters"
            / "persistence"
            / "migrations"
            / "versions"
            / "0001_initial.py"
        )
        .read_text()
    )
    (versions_dir / "0001_initial.py").write_text(v1_source)

    first = PersistenceAdapter(db_path, migrations_dir=migrations_root)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=_result())
    first.save(record)
    del first

    (versions_dir / "0002_add_note_column.py").write_text(
        '''
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

import sqlalchemy as sa
from alembic import op


def upgrade() -> None:
    op.add_column("interaction_records", sa.Column("note", sa.String, nullable=True))


def downgrade() -> None:
    op.drop_column("interaction_records", "note")
'''
    )

    second = PersistenceAdapter(db_path, migrations_dir=migrations_root)

    engine = create_engine(f"sqlite:///{db_path}")
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0002"
    assert second.get(record.id) == record


def test_list_cycles_returns_distinct_cycles_ordered_by_most_recent_activity(adapter):
    cycle_a, cycle_b, cycle_c = uuid4(), uuid4(), uuid4()
    adapter.save(InteractionRecord(cycle_id=cycle_a, sequence=1, request=_request()))
    adapter.save(InteractionRecord(cycle_id=cycle_b, sequence=1, request=_request()))
    adapter.save(InteractionRecord(cycle_id=cycle_b, sequence=2, request=_request()))
    adapter.save(InteractionRecord(cycle_id=cycle_c, sequence=1, request=_request()))

    cycles = adapter.list_cycles()

    assert cycles == [cycle_c, cycle_b, cycle_a]


def test_list_cycles_returns_empty_list_for_empty_database(adapter):
    assert adapter.list_cycles() == []


def test_delete_cycle_removes_only_the_target_cycles_records(adapter):
    # Increment 15 AC3: cross-cycle isolation, verified against a real
    # SQLite-backed adapter, not a mock.
    cycle_a, cycle_b = uuid4(), uuid4()
    record_a1 = InteractionRecord(cycle_id=cycle_a, sequence=1, request=_request())
    record_a2 = InteractionRecord(cycle_id=cycle_a, sequence=2, request=_request())
    record_b1 = InteractionRecord(
        cycle_id=cycle_b, sequence=1, request=_request(), result=_result()
    )
    for record in (record_a1, record_a2, record_b1):
        adapter.save(record)

    adapter.delete_cycle(cycle_a)

    assert adapter.list_by_cycle(cycle_a) == []
    assert adapter.list_by_cycle(cycle_b) == [record_b1]


def test_delete_cycle_is_a_no_op_for_an_unknown_cycle_id(adapter):
    cycle_id = uuid4()
    record = InteractionRecord(cycle_id=cycle_id, sequence=1, request=_request())
    adapter.save(record)

    adapter.delete_cycle(uuid4())

    assert adapter.list_by_cycle(cycle_id) == [record]


def test_fresh_database_can_apply_a_second_migration_in_sequence(tmp_path):
    migrations_root = tmp_path / "migrations_seq"
    migrations_root.mkdir()
    versions_dir = migrations_root / "versions"
    versions_dir.mkdir()

    import pathlib

    base = pathlib.Path(__file__).resolve().parents[3] / "adapters" / "persistence" / "migrations"
    (migrations_root / "env.py").write_text((base / "env.py").read_text())
    v1_source = (base / "versions" / "0001_initial.py").read_text()
    (versions_dir / "0001_initial.py").write_text(v1_source)
    (versions_dir / "0002_add_note_column.py").write_text(
        '''
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

import sqlalchemy as sa
from alembic import op


def upgrade() -> None:
    op.add_column("interaction_records", sa.Column("note", sa.String, nullable=True))


def downgrade() -> None:
    op.drop_column("interaction_records", "note")
'''
    )

    db_file = str(migrations_root.parent / "seq.sqlite3")
    PersistenceAdapter(db_file, migrations_dir=migrations_root)

    engine = create_engine(f"sqlite:///{db_file}")
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert version == "0002"


def _write_v2_migration(versions_dir: Path) -> None:
    (versions_dir / "0002_add_note_column.py").write_text(
        '''
revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

import sqlalchemy as sa
from alembic import op


def upgrade() -> None:
    op.add_column("interaction_records", sa.Column("note", sa.String, nullable=True))


def downgrade() -> None:
    op.drop_column("interaction_records", "note")
'''
    )


def _scaffold_migrations(tmp_path, name: str) -> Path:
    migrations_root = tmp_path / name
    migrations_root.mkdir()
    versions_dir = migrations_root / "versions"
    versions_dir.mkdir()

    base = Path(__file__).resolve().parents[3] / "adapters" / "persistence" / "migrations"
    (migrations_root / "env.py").write_text((base / "env.py").read_text())
    initial_source = (base / "versions" / "0001_initial.py").read_text()
    (versions_dir / "0001_initial.py").write_text(initial_source)
    return migrations_root


def test_backup_is_written_before_a_pending_migration_applies(tmp_path, db_path):
    migrations_root = _scaffold_migrations(tmp_path, "migrations_backup")
    first = PersistenceAdapter(db_path, migrations_dir=migrations_root)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=_result())
    first.save(record)
    del first

    backups_dir = Path(db_path).parent / "backups"
    assert not backups_dir.exists() or list(backups_dir.iterdir()) == []

    _write_v2_migration(migrations_root / "versions")
    PersistenceAdapter(db_path, migrations_dir=migrations_root)

    backups = list(backups_dir.iterdir())
    assert len(backups) == 1
    if sys.platform != "win32":
        # Increment A: see test_database_file_is_restricted_to_owner_permissions.
        assert stat.S_IMODE(os.stat(backups[0]).st_mode) == 0o600
        assert stat.S_IMODE(os.stat(backups_dir).st_mode) == 0o700


def test_backup_restores_to_a_readable_consistent_database(tmp_path, db_path):
    migrations_root = _scaffold_migrations(tmp_path, "migrations_restore")
    first = PersistenceAdapter(db_path, migrations_dir=migrations_root)
    record = InteractionRecord(cycle_id=uuid4(), sequence=1, request=_request(), result=_result())
    first.save(record)
    del first

    _write_v2_migration(migrations_root / "versions")
    PersistenceAdapter(db_path, migrations_dir=migrations_root)

    backups_dir = Path(db_path).parent / "backups"
    backups = list(backups_dir.iterdir())
    assert len(backups) == 1

    restored_path = tmp_path / "restored.sqlite3"
    restored_path.write_bytes(backups[0].read_bytes())

    engine = create_engine(f"sqlite:///{restored_path}")
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        row_payload = connection.execute(
            text("SELECT payload FROM interaction_records WHERE id = :id"),
            {"id": str(record.id)},
        ).scalar_one()

    assert version == "0001"  # pre-migration revision, not the post-migration "0002"
    assert InteractionRecord.model_validate_json(row_payload) == record


def test_no_backup_on_first_run(db_path):
    PersistenceAdapter(db_path)

    backups_dir = Path(db_path).parent / "backups"
    assert not backups_dir.exists()


def test_no_backup_when_database_already_at_head(db_path):
    PersistenceAdapter(db_path)
    PersistenceAdapter(db_path)  # reconstruction against an already-current database

    backups_dir = Path(db_path).parent / "backups"
    assert not backups_dir.exists() or list(backups_dir.iterdir()) == []


def test_in_memory_database_takes_no_backup():
    # No file ever exists for ":memory:"; _backup_before_migration must not
    # attempt to back it up (and must not raise).
    PersistenceAdapter(":memory:")
