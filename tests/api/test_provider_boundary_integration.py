"""Increment C AC1-AC7: real-boundary integration tests for the Provider Integration Component.

Unlike `tests/adapters/providers/*` (adapter-level units) and most of
`test_handlers.py` (which substitutes `FakeAIProviderPort` for
`composition.provider_adapter`), every test here keeps the REAL
`AIProviderAdapter`/`PerplexityProviderAdapter`/`PerplexityCatalogClient` wired
through the real `Composition`/`ProviderService`, mocking HTTP only at each
adapter's own `_client`/`_catalog._client` transport edge, and asserts against
the persisted record (`composition.records.get`/`list_by_cycle`) and/or the
RPC-serialized output (`handlers`), not an adapter method's return value taken
in isolation.
"""

from __future__ import annotations

import uuid

import httpx
import pytest


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _chat_response(**overrides) -> dict:
    payload = {
        "model": "gpt-4o-mini",
        "choices": [{"message": {"content": "hi"}}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
    }
    payload.update(overrides)
    return payload


def _catalog_response(model_id: str, input_price: str, output_price: str) -> dict:
    return {
        "data": [
            {
                "id": model_id,
                "pricing": {"input": input_price, "output": output_price},
            }
        ]
    }


def _request(provider_id: str, model_id: str, history: list | None = None) -> dict:
    return {
        "input": "hello",
        "provider_id": provider_id,
        "model_id": model_id,
        "parameters": {},
        "history": history or [],
    }


# AC1 -------------------------------------------------------------------


def test_openai_vs_perplexity_comparison_attributes_persisted_records_correctly(
    handlers, composition
):
    handlers.set_credential("openai", "test-openai-secret-value")
    handlers.set_credential("perplexity", "pplx-secret")

    composition.provider_adapter._client = _mock_client(
        lambda request: httpx.Response(200, json=_chat_response())
    )
    composition.perplexity_adapter._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_chat_response(model="perplexity/test-model")
        )
    )
    composition.perplexity_catalog._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_catalog_response("perplexity/test-model", "1.0", "2.0")
        )
    )

    cycle_id = str(uuid.uuid4())
    openai_record = handlers.initiate(_request("openai", "gpt-4o-mini"), cycle_id)
    perplexity_record = handlers.initiate(
        _request("perplexity", "perplexity/test-model"), str(uuid.uuid4())
    )

    assert openai_record["request"]["provider_id"] == "openai"
    assert openai_record["result"]["metrics"]["cost"]["source"] == "openai_static_table"

    assert perplexity_record["request"]["provider_id"] == "perplexity"
    assert perplexity_record["result"]["metrics"]["cost"]["source"] == "perplexity_catalog"

    # Both actually persisted and independently retrievable through the real path.
    assert handlers.get(openai_record["id"])["request"]["provider_id"] == "openai"
    assert handlers.get(perplexity_record["id"])["request"]["provider_id"] == "perplexity"


# AC2 -------------------------------------------------------------------


def test_multi_turn_conversation_with_mid_conversation_provider_switch(handlers, composition):
    handlers.set_credential("openai", "test-openai-secret-value")
    handlers.set_credential("perplexity", "pplx-secret")

    composition.provider_adapter._client = _mock_client(
        lambda request: httpx.Response(200, json=_chat_response())
    )
    composition.perplexity_adapter._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_chat_response(model="perplexity/test-model")
        )
    )
    composition.perplexity_catalog._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_catalog_response("perplexity/test-model", "1.0", "2.0")
        )
    )

    cycle_id = str(uuid.uuid4())
    first = handlers.initiate(_request("openai", "gpt-4o-mini"), cycle_id)
    second = handlers.initiate(_request("perplexity", "perplexity/test-model"), cycle_id)

    assert second["request"]["history"] == [{"input": "hello", "output": "hi"}]
    assert first["request"]["provider_id"] != second["request"]["provider_id"]

    listed = handlers.list_by_cycle(cycle_id)
    assert [record["id"] for record in listed] == [first["id"], second["id"]]

    summary = handlers.get_cycle_summary(cycle_id)
    assert summary["interaction_count"] == 2
    assert summary["cycle_id"] == cycle_id


# AC3 -------------------------------------------------------------------


def test_authentication_failure_is_distinguished_from_model_unavailable(handlers, composition):
    handlers.set_credential("openai", "test-openai-secret-value")
    handlers.set_credential("perplexity", "pplx-secret")

    composition.provider_adapter._client = _mock_client(
        lambda request: httpx.Response(401, json={"error": {"message": "invalid key"}})
    )
    composition.perplexity_adapter._client = _mock_client(
        lambda request: httpx.Response(404, json={"error": {"message": "unknown model"}})
    )

    with pytest.raises(Exception) as auth_excinfo:
        handlers.initiate(_request("openai", "gpt-4o-mini"), str(uuid.uuid4()))

    with pytest.raises(Exception) as unavailable_excinfo:
        handlers.initiate(
            _request("perplexity", "perplexity/unknown-model"), str(uuid.uuid4())
        )

    from core.ports.provider import ProviderAuthenticationError

    assert isinstance(auth_excinfo.value, ProviderAuthenticationError)
    assert not isinstance(unavailable_excinfo.value, ProviderAuthenticationError)
    assert "unavailable to the configured Perplexity account" in str(unavailable_excinfo.value)

    # Neither failed attempt leaves a persisted record for its own cycle.
    assert handlers.list_cycles() == []


# AC4 -------------------------------------------------------------------


def test_timeout_surfaces_as_provider_response_error_with_no_leaked_credential(
    handlers, composition
):
    secret = "test-openai-timeout-secret-value"
    handlers.set_credential("openai", secret)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out", request=request)

    composition.provider_adapter._client = _mock_client(handler)

    from adapters.providers._openai_compatible import ProviderResponseError

    with pytest.raises(ProviderResponseError) as excinfo:
        handlers.initiate(_request("openai", "gpt-4o-mini"), str(uuid.uuid4()))

    assert secret not in str(excinfo.value)
    assert "Bearer" not in str(excinfo.value)
    assert handlers.list_cycles() == []


# AC5 -------------------------------------------------------------------


def test_malformed_response_surfaces_through_to_the_real_boundary(handlers, composition):
    handlers.set_credential("openai", "test-openai-secret-value")

    composition.provider_adapter._client = _mock_client(
        lambda request: httpx.Response(200, content=b"not json at all")
    )

    from adapters.providers._openai_compatible import ProviderResponseError

    with pytest.raises(ProviderResponseError):
        handlers.initiate(_request("openai", "gpt-4o-mini"), str(uuid.uuid4()))

    assert handlers.list_cycles() == []


# AC6 -------------------------------------------------------------------


def test_catalog_unavailability_never_destroys_a_result(handlers, composition):
    handlers.set_credential("perplexity", "pplx-secret")

    composition.perplexity_adapter._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_chat_response(model="perplexity/test-model")
        )
    )

    # PerplexityProviderAdapter captures its catalog reference at construction
    # time (adapter.py:97, `self._catalog = catalog`) and never re-reads it off
    # `composition` — unlike ProviderService.list_models(), which reads
    # `composition.perplexity_catalog` live on every call. Reassigning
    # `composition.perplexity_catalog` to a stub object would therefore be a
    # no-op for this execute() path: the adapter would keep calling the ORIGINAL
    # catalog instance. Mutating that same shared instance's own `_client`
    # (not reassigning the `composition.perplexity_catalog` attribute) is what
    # actually reaches the adapter, and keeps this test mocking HTTP only at
    # the transport edge, consistent with every other test in this file.
    composition.perplexity_catalog._client = _mock_client(
        lambda request: httpx.Response(503, text="catalog unavailable")
    )

    cycle_id = str(uuid.uuid4())
    record = handlers.initiate(
        _request("perplexity", "perplexity/test-model"), cycle_id
    )

    assert record["result"]["metrics"]["input_tokens"] == 10
    assert record["result"]["metrics"]["output_tokens"] == 5
    assert record["result"]["metrics"]["duration"] is not None
    assert record["result"]["metrics"]["cost"] is None

    retrieved = handlers.get(record["id"])
    assert retrieved["result"]["metrics"]["cost"] is None


# AC7 -------------------------------------------------------------------


def test_valid_usage_with_unknown_pricing_is_counted_in_cycle_aggregation(handlers, composition):
    handlers.set_credential("openai", "test-openai-secret-value")

    composition.provider_adapter._client = _mock_client(
        lambda request: httpx.Response(
            200, json=_chat_response(model="gpt-unpriced-model")
        )
    )

    cycle_id = str(uuid.uuid4())
    record = handlers.initiate(_request("openai", "gpt-unpriced-model"), cycle_id)

    assert record["result"]["metrics"]["cost"] is None
    assert record["result"]["metrics"]["input_tokens"] == 10
    assert record["result"]["metrics"]["duration"] is not None

    summary = handlers.get_cycle_summary(cycle_id)
    assert summary["interactions_with_unknown_cost"] == 1
    assert summary["total_cost"] == "0"
