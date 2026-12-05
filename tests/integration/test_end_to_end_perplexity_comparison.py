"""Increment C AC11: a real-API OpenAI-vs-Perplexity comparison, credential-gated.

Extends `test_end_to_end_clean_interaction.py`'s established convention
(ATRIA_TEST_OPENAI_API_KEY, `pytest.skip(..., allow_module_level=True)`) to a
real Perplexity credential, rather than inventing a new one. Executed only
when both real API keys are supplied out-of-band by the operator; otherwise
this increment's verification report must name this scenario explicitly as
NOT EXECUTED, with its expected cost/scope (a handful of minimal-token Chat
Completions calls against each provider, bounded and non-recurring) — never
silently skipped.
"""

import os
import sys
import uuid

import pytest

OPENAI_API_KEY = os.environ.get("ATRIA_TEST_OPENAI_API_KEY")
PERPLEXITY_API_KEY = os.environ.get("ATRIA_TEST_PERPLEXITY_API_KEY")

if sys.platform not in ("darwin", "win32") or not OPENAI_API_KEY or not PERPLEXITY_API_KEY:
    pytest.skip(
        "requires a platform with a real CredentialPort implementation "
        "(darwin or win32), ATRIA_TEST_OPENAI_API_KEY, and "
        "ATRIA_TEST_PERPLEXITY_API_KEY (operator-supplied real keys for this "
        "acceptance-level evidence, not run unattended in CI).",
        allow_module_level=True,
    )

from adapters.credentials.select import real_credential_adapter  # noqa: E402
from adapters.persistence.adapter import PersistenceAdapter  # noqa: E402
from adapters.providers.openai.adapter import AIProviderAdapter  # noqa: E402
from adapters.providers.perplexity.adapter import PerplexityProviderAdapter  # noqa: E402
from adapters.providers.perplexity.catalog import PerplexityCatalogClient  # noqa: E402
from core.interaction.models import InteractionRequest, ProviderConfiguration  # noqa: E402
from core.interaction.operations import InteractionManagement  # noqa: E402
from core.records.operations import InteractionRecordManagement  # noqa: E402

OPENAI_ENDPOINT = "https://api.openai.com/v1/chat/completions"
PERPLEXITY_ENDPOINT = "https://api.perplexity.ai/orchestrator/v1/chat/completions"
PERPLEXITY_MODELS_ENDPOINT = "https://api.perplexity.ai/orchestrator/v1/models"


def test_openai_vs_perplexity_real_api_comparison_persists_distinct_records(tmp_path):
    service = f"com.atria.credentials.test.{uuid.uuid4().hex[:8]}"
    credentials = real_credential_adapter(service)
    credentials.store("openai-acceptance-test", OPENAI_API_KEY)
    credentials.store("perplexity-acceptance-test", PERPLEXITY_API_KEY)
    try:
        persistence = PersistenceAdapter(str(tmp_path / "atria.sqlite3"))
        records = InteractionRecordManagement(persistence)
        providers = {
            "openai": ProviderConfiguration(
                provider_id="openai",
                endpoint=OPENAI_ENDPOINT,
                credential_reference="openai-acceptance-test",
            ),
            "perplexity": ProviderConfiguration(
                provider_id="perplexity",
                endpoint=PERPLEXITY_ENDPOINT,
                credential_reference="perplexity-acceptance-test",
            ),
        }
        openai_adapter = AIProviderAdapter(providers, credentials)
        catalog = PerplexityCatalogClient(providers, credentials, PERPLEXITY_MODELS_ENDPOINT)
        perplexity_adapter = PerplexityProviderAdapter(providers, credentials, catalog)

        openai_cycle = InteractionManagement(
            uuid.uuid4(), openai_adapter, credentials, records, providers
        )
        perplexity_cycle = InteractionManagement(
            uuid.uuid4(), perplexity_adapter, credentials, records, providers
        )

        openai_record = openai_cycle.initiate(
            InteractionRequest(
                input="Reply with exactly the word: pong",
                provider_id="openai",
                model_id="gpt-4o-mini",
                parameters={"max_tokens": 5},
            )
        )
        perplexity_record = perplexity_cycle.initiate(
            InteractionRequest(
                input="Reply with exactly the word: pong",
                provider_id="perplexity",
                model_id="sonar",
                parameters={"max_tokens": 5},
            )
        )

        assert openai_record.request.provider_id == "openai"
        assert perplexity_record.request.provider_id == "perplexity"
        assert openai_record.result.output
        assert perplexity_record.result.output

        # Each key checked against BOTH records, not only its own: a
        # cross-provider leak (e.g. the OpenAI key surfacing in the
        # Perplexity record) would otherwise go undetected.
        for key in (OPENAI_API_KEY, PERPLEXITY_API_KEY):
            secret_fragment = key[-8:]
            for record in (openai_record, perplexity_record):
                assert secret_fragment not in str(record)
    finally:
        credentials.delete("openai-acceptance-test")
        credentials.delete("perplexity-acceptance-test")
