"""Expansion 05 AC10: the Perplexity provider registry entry.

Lives outside tests/api/ deliberately, matching tests/test_api_config.py:
api/config.py itself has no platform dependency.
"""

from api.config import credential_reference, load_providers, perplexity_models_endpoint


def test_load_providers_includes_a_perplexity_entry_with_the_documented_default_endpoint():
    providers = load_providers()

    assert providers["perplexity"].provider_id == "perplexity"
    assert providers["perplexity"].endpoint == "https://api.perplexity.ai/orchestrator/v1/chat/completions"
    assert providers["perplexity"].credential_reference == "atria.provider.perplexity"


def test_perplexity_chat_endpoint_is_overridable_via_env_var(monkeypatch):
    monkeypatch.setenv(
        "ATRIA_PROVIDER_PERPLEXITY_ENDPOINT", "https://override.invalid/chat/completions"
    )

    providers = load_providers()

    assert providers["perplexity"].endpoint == "https://override.invalid/chat/completions"


def test_perplexity_models_endpoint_defaults_to_the_documented_url(monkeypatch):
    monkeypatch.delenv("ATRIA_PROVIDER_PERPLEXITY_MODELS_ENDPOINT", raising=False)

    assert perplexity_models_endpoint() == "https://api.perplexity.ai/orchestrator/v1/models"


def test_perplexity_models_endpoint_is_overridable_via_env_var(monkeypatch):
    monkeypatch.setenv(
        "ATRIA_PROVIDER_PERPLEXITY_MODELS_ENDPOINT", "https://override.invalid/models"
    )

    assert perplexity_models_endpoint() == "https://override.invalid/models"


def test_credential_reference_is_unchanged_for_perplexity():
    assert credential_reference("perplexity") == "atria.provider.perplexity"
