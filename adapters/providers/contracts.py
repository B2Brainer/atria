"""Minimal internal contract shared across provider catalogs: ModelDescriptor.

The only shape genuinely common to every provider's catalog data today.
Execution's shared contract is `core/ports/provider.py`'s `AIProviderPort`,
reused as-is — this module holds no additional, speculative shared surface.
"""

from __future__ import annotations

from pydantic import BaseModel


class ModelDescriptor(BaseModel):
    provider_id: str
    model_id: str
    display_name: str
    context_window: int | None = None
