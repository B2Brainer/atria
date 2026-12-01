"""Interaction data models: a request to an AI provider and the result it returns."""

from decimal import Decimal

from pydantic import BaseModel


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


class ExecutionMetrics(BaseModel):
    input_tokens: int
    output_tokens: int
    duration: float
    cost: Decimal


class InteractionResult(BaseModel):
    output: str
    status: str
    metrics: ExecutionMetrics | None = None
