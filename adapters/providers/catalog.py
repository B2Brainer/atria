"""Static catalog of AI models Atria can actually execute today.

Scoped to `provider_id`s with a real, executable adapter
(`adapters/providers/adapter.py`'s single OpenAI Chat Completions wire
shape) — adding a catalog entry for a provider without a real adapter would
expose a model Atria cannot actually run. Extending this list with further
OpenAI-compatible models, or adding a second provider once a real adapter
for it exists, is a data change here only; it requires no change to the
`list_models` handler or to the renderer's selector component.
"""

from __future__ import annotations

from pydantic import BaseModel


class ModelDescriptor(BaseModel):
    provider_id: str
    model_id: str
    display_name: str
    context_window: int | None = None


AVAILABLE_MODELS: list[ModelDescriptor] = [
    ModelDescriptor(
        provider_id="openai",
        model_id="gpt-4o-mini",
        display_name="GPT-4o mini",
        context_window=128_000,
    ),
]
