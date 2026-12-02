"""AC1: AVAILABLE_MODELS is scoped to providers Atria can actually execute today."""

from adapters.providers.catalog import AVAILABLE_MODELS


def test_available_models_only_lists_providers_with_a_real_executable_adapter():
    assert {model.provider_id for model in AVAILABLE_MODELS} == {"openai"}


def test_available_models_contains_the_already_wired_gpt4o_mini_entry():
    assert any(
        model.provider_id == "openai" and model.model_id == "gpt-4o-mini"
        for model in AVAILABLE_MODELS
    )
