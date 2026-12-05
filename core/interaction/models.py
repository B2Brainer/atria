"""Interaction data models: a request to an AI provider and the result it returns."""

from decimal import Decimal

from pydantic import BaseModel, model_validator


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
        was never recorded for it.
        """
        if not isinstance(data, dict):
            return data
        cost = data.get("cost")
        if cost is None or isinstance(cost, (dict, CostInfo)):
            return data
        return {
            **data,
            "cost": {"amount": cost, "source": "historical_unrecorded"},
        }


class InteractionResult(BaseModel):
    output: str
    status: str
    metrics: ExecutionMetrics | None = None
