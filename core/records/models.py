"""Record data models: an AI usage cycle and the interaction records it contains."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from core.interaction.models import InteractionRequest, InteractionResult


class AIUsageCycle(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class InteractionRecord(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    cycle_id: UUID
    sequence: int
    request: InteractionRequest
    result: InteractionResult | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CycleSummary(BaseModel):
    """A derived, non-persisted read model (Increment 15 Expected Behavior item 1).

    Computed entirely from an `AIUsageCycle`'s `InteractionRecord`s at read
    time — no new storage, no new field on `AIUsageCycle` itself.
    """

    cycle_id: UUID
    models_used: list[str]
    status: str
    started_at: datetime
    last_activity_at: datetime
    total_duration: float
    total_input_tokens: int
    total_output_tokens: int
    total_cost: Decimal
    interaction_count: int
    interactions_with_unknown_cost: int
