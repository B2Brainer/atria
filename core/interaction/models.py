"""Interaction data models: a request to an AI provider and the result it returns."""

from decimal import Decimal

from pydantic import BaseModel, field_validator, model_validator

# A provider response's echoed model string is untrusted content: bound its
# length before it is persisted and re-served over RPC, rather than trusting
# the provider not to send something pathological.
_MAX_REPORTED_MODEL_ID_LENGTH = 200

# The exact scalar shapes a pre-increment record's bare `cost` could ever
# have serialized as. `bool` is an `int` subclass in Python, so it is
# excluded explicitly — the same pattern as
# `_openai_compatible.is_valid_token_count` elsewhere in this codebase.
_LEGACY_COST_SCALAR_TYPES = (str, int, float, Decimal)


class ProviderConfiguration(BaseModel):
    provider_id: str
    endpoint: str
    credential_reference: str


class InteractionTurn(BaseModel):
    """A prior interaction's input/output, carried as inherited context.

    Provider-agnostic on purpose: translating a turn into a provider-native
    message (e.g. an OpenAI {"role", "content"} pair) is the adapter's job,
    not the core's (Increment E Constraints).
    """

    input: str
    output: str


class InteractionRequest(BaseModel):
    input: str
    provider_id: str
    model_id: str
    parameters: dict = {}
    history: list[InteractionTurn] = []


class CostInfo(BaseModel):
    """A monetary cost snapshot: the amount applied plus its provenance.

    Not the reconciled provider invoice — an estimate derived from reported
    usage and the rate applied at execution time (or, for a record persisted
    before this shape existed, a historical placeholder with no per-unit
    rate, since no such rate was recorded then and none is fabricated now).
    """

    amount: Decimal
    currency: str = "USD"
    source: str
    input_price_per_million: Decimal | None = None
    output_price_per_million: Decimal | None = None

    @field_validator("amount")
    @classmethod
    def _amount_must_be_finite(cls, value: Decimal) -> Decimal:
        # A legacy record's bare `cost` is wrapped with no shape validation
        # of its own (ExecutionMetrics._wrap_legacy_cost below); without this
        # guard a malformed "NaN"/"Infinity" value would silently poison
        # every Decimal sum it is later added into (e.g. CycleSummary.total_cost).
        if not value.is_finite():
            raise ValueError("CostInfo.amount must be a finite Decimal")
        return value


class ExecutionMetrics(BaseModel):
    """Independently optional: a missing price never discards known usage/duration."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    duration: float | None = None
    cost: CostInfo | None = None
    requested_model_id: str | None = None
    reported_model_id: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _wrap_legacy_cost(cls, data: object) -> object:
        """Read a pre-increment record's bare Decimal-as-string/number `cost`.

        Before this change, `cost` was a required, bare `Decimal`. Such a
        record's `cost` deserializes here as a `str`/`int`/`float`, not a
        `CostInfo` mapping; wrap it without fabricating a per-unit rate that
        was never recorded for it. A shape the legacy format could never
        have produced (e.g. a bool or a list) is left for ExecutionMetrics'
        own field validation to reject, rather than mislabeled as history.
        """
        if not isinstance(data, dict):
            return data

        data = dict(data)

        reported_model_id = data.get("reported_model_id")
        if (
            isinstance(reported_model_id, str)
            and len(reported_model_id) > _MAX_REPORTED_MODEL_ID_LENGTH
        ):
            data["reported_model_id"] = reported_model_id[:_MAX_REPORTED_MODEL_ID_LENGTH]

        cost = data.get("cost")
        is_legacy_scalar = isinstance(cost, _LEGACY_COST_SCALAR_TYPES) and not isinstance(
            cost, bool
        )
        if is_legacy_scalar:
            data["cost"] = {"amount": cost, "source": "historical_unrecorded"}
        return data


class InteractionResult(BaseModel):
    output: str
    status: str
    metrics: ExecutionMetrics | None = None
