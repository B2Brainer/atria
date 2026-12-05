"""Aggregates model catalogs across registered providers.

Unifies the interface of catalog consultation without unifying the source:
OpenAI's catalog is `adapters/providers/openai/catalog.py`'s static,
hardcoded list; Perplexity's is a live, authenticated, tier-aware fetch via
`adapters/providers/perplexity/catalog.py`'s `PerplexityCatalogClient`. A
missing Perplexity credential or a live-fetch failure degrades to
"OpenAI only" — `list_available_models` never raises on that account,
matching the pre-reorganization contract `api/handlers.py:list_models()`
implemented inline.

`ModelDescriptor` is re-exported from `adapters.providers.contracts` (its
actual home) so existing call sites that import it from here keep working.
`AVAILABLE_MODELS` is re-exported from `adapters.providers.openai.catalog`
for the same reason.
"""

from __future__ import annotations

from adapters.providers.contracts import ModelDescriptor
from adapters.providers.openai.catalog import AVAILABLE_MODELS
from adapters.providers.perplexity.catalog import PerplexityCatalogClient, PerplexityCatalogError

__all__ = ["ModelDescriptor", "AVAILABLE_MODELS", "list_available_models"]


def list_available_models(perplexity_catalog: PerplexityCatalogClient) -> list[ModelDescriptor]:
    models = list(AVAILABLE_MODELS)
    try:
        perplexity_models = perplexity_catalog.list_models()
    except PerplexityCatalogError:
        perplexity_models = []
    models.extend(
        ModelDescriptor(
            provider_id="perplexity",
            model_id=model.model_id,
            display_name=model.display_name,
            context_window=None,
        )
        for model in perplexity_models
    )
    return models
