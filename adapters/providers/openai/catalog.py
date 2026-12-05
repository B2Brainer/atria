"""Static catalog of OpenAI models Atria can actually execute today.

Scoped to models `adapters/providers/openai/adapter.py`'s single OpenAI Chat
Completions wire shape can actually run. Extending this list with further
OpenAI-compatible models is a data change here only; it requires no change to
`adapters/providers/catalog.py`'s aggregation or the renderer's selector
component.
"""

from __future__ import annotations

from adapters.providers.contracts import ModelDescriptor

AVAILABLE_MODELS: list[ModelDescriptor] = [
    ModelDescriptor(
        provider_id="openai",
        model_id="gpt-4o-mini",
        display_name="GPT-4o mini",
        context_window=128_000,
    ),
]
