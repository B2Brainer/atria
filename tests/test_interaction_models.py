"""Acceptance criterion 2 (interaction-side models): fields and cardinalities per the Data spec."""

from decimal import Decimal

import pytest
from core.interaction.models import (
    CostInfo,
    ExecutionMetrics,
    InteractionRequest,
    InteractionResult,
    ProviderConfiguration,
)
from pydantic import ValidationError


def test_interaction_request_requires_its_fields():
    request = InteractionRequest(
        input="hello", provider_id="anthropic", model_id="claude", parameters={"temperature": 0.2}
    )
    assert request.input == "hello"
    assert request.provider_id == "anthropic"
    assert request.model_id == "claude"
    assert request.parameters == {"temperature": 0.2}


def test_interaction_request_missing_required_field_fails_validation():
    with pytest.raises(ValidationError):
        InteractionRequest(provider_id="anthropic", model_id="claude")


def test_interaction_request_history_defaults_empty():
    request = InteractionRequest(input="hello", provider_id="anthropic", model_id="claude")
    assert request.history == []


def test_interaction_request_without_a_history_key_deserializes_with_empty_history():
    # A record persisted before Increment E has no "history" key in its stored
    # JSON payload at all — the field did not exist at write time. It must
    # still deserialize, with history empty/absent, which is historically
    # accurate (that interaction really was sent with no inherited context),
    # not a retrofitted or falsely-represented claim (Increment E AC7).
    pre_increment_payload = {
        "input": "hello",
        "provider_id": "anthropic",
        "model_id": "claude",
        "parameters": {},
    }
    request = InteractionRequest.model_validate(pre_increment_payload)
    assert request.history == []


def test_execution_metrics_fields():
    metrics = ExecutionMetrics(
        input_tokens=10,
        output_tokens=20,
        duration=1.5,
        cost=CostInfo(amount=Decimal("0.003"), source="openai_static_table"),
    )
    assert metrics.input_tokens == 10
    assert metrics.output_tokens == 20
    assert metrics.duration == 1.5
    assert metrics.cost.amount == Decimal("0.003")


def test_execution_metrics_fields_are_independently_optional():
    metrics = ExecutionMetrics()
    assert metrics.input_tokens is None
    assert metrics.output_tokens is None
    assert metrics.duration is None
    assert metrics.cost is None
    assert metrics.requested_model_id is None
    assert metrics.reported_model_id is None

    partial = ExecutionMetrics(input_tokens=10, duration=1.5)
    assert partial.input_tokens == 10
    assert partial.duration == 1.5
    assert partial.output_tokens is None
    assert partial.cost is None


def test_cost_info_requires_amount_and_source():
    with pytest.raises(ValidationError):
        CostInfo()

    cost = CostInfo(amount=Decimal("0.5"), source="openai_static_table")
    assert cost.currency == "USD"
    assert cost.input_price_per_million is None
    assert cost.output_price_per_million is None


def test_execution_metrics_reads_legacy_bare_decimal_cost():
    legacy_payload = {
        "input_tokens": 10,
        "output_tokens": 20,
        "duration": 1.5,
        "cost": "0.003",
    }
    metrics = ExecutionMetrics.model_validate(legacy_payload)
    assert metrics.cost == CostInfo(amount=Decimal("0.003"), source="historical_unrecorded")
    assert metrics.cost.input_price_per_million is None
    assert metrics.cost.output_price_per_million is None


def test_execution_metrics_rejects_a_cost_shape_the_legacy_format_never_produced():
    # A bool or a list was never a valid legacy `cost` (that format only ever
    # serialized a Decimal-as-string/number) — such a shape must be rejected
    # by ExecutionMetrics' own field validation, not silently mislabeled as
    # "historical_unrecorded" and then coerced into some other value.
    with pytest.raises(ValidationError):
        ExecutionMetrics.model_validate({"cost": True})
    with pytest.raises(ValidationError):
        ExecutionMetrics.model_validate({"cost": [1, 2]})


def test_cost_info_rejects_a_non_finite_amount():
    with pytest.raises(ValidationError):
        CostInfo(amount=Decimal("NaN"), source="openai_static_table")
    with pytest.raises(ValidationError):
        CostInfo(amount=Decimal("Infinity"), source="openai_static_table")


def test_execution_metrics_rejects_a_legacy_cost_that_is_not_finite():
    # The same guard applies when a non-finite amount arrives through the
    # legacy-wrap path, e.g. a corrupted pre-increment payload.
    with pytest.raises(ValidationError):
        ExecutionMetrics.model_validate({"cost": "NaN"})


def test_execution_metrics_truncates_an_overlong_reported_model_id():
    # reported_model_id is untrusted, provider-echoed content; it must never
    # be persisted/served unbounded.
    overlong = "x" * 500
    metrics = ExecutionMetrics.model_validate({"reported_model_id": overlong})
    assert len(metrics.reported_model_id) == 200
    assert metrics.reported_model_id == "x" * 200


def test_interaction_result_metrics_is_optional():
    result = InteractionResult(output="hi", status="success")
    assert result.metrics is None

    result_with_metrics = InteractionResult(
        output="hi",
        status="success",
        metrics=ExecutionMetrics(
            input_tokens=1,
            output_tokens=1,
            duration=0.1,
            cost=CostInfo(amount=Decimal("0"), source="openai_static_table"),
        ),
    )
    assert result_with_metrics.metrics is not None


def test_interaction_result_missing_required_field_fails_validation():
    with pytest.raises(ValidationError):
        InteractionResult(status="success")


def test_provider_configuration_fields():
    config = ProviderConfiguration(
        provider_id="anthropic", endpoint="https://api.anthropic.com", credential_reference="ref-1"
    )
    assert config.provider_id == "anthropic"
    assert config.endpoint == "https://api.anthropic.com"
    assert config.credential_reference == "ref-1"
