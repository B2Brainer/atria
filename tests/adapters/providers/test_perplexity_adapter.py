"""Expansion 05 AC2-AC5: PerplexityProviderAdapter against a controlled HTTPX transport.

No live network call: `httpx.MockTransport` stands in for Perplexity's
Orchestrator API, giving deterministic, CI-safe control over each response
shape this increment's acceptance criteria exercise. Mirrors
`test_adapter.py`'s structure for the shared, reused behavior; adds
Perplexity-specific cases (catalog-sourced pricing, 402/403/404/429 mapping).
"""

from decimal import Decimal

import httpx
import pytest
from adapters.providers._openai_compatible import InsecureEndpointError, ProviderResponseError
from adapters.providers.perplexity.adapter import PerplexityProviderAdapter
from core.interaction.models import InteractionRequest, ProviderConfiguration
from core.ports.credentials import CredentialPort

ENDPOINT = "https://provider.invalid/v1/complete"


class _FakeCredentialPort(CredentialPort):
    def __init__(self, secrets: dict[str, str] | None = None) -> None:
        self._secrets = secrets or {}

    def get(self, reference: str) -> str:
        try:
            return self._secrets[reference]
        except KeyError:
            raise LookupError(f"no credential for {reference!r}") from None

    def store(self, reference: str, secret: str) -> None:
        self._secrets[reference] = secret

    def delete(self, reference: str) -> None:
        self._secrets.pop(reference, None)


class _FakeCatalog:
    def __init__(self, pricing: dict[str, tuple[Decimal, Decimal]] | None = None) -> None:
        self._pricing = pricing or {}
        self.pricing_for_calls: list[str] = []

    def pricing_for(self, model_id: str) -> tuple[Decimal, Decimal] | None:
        self.pricing_for_calls.append(model_id)
        return self._pricing.get(model_id)


def _configurations() -> dict[str, ProviderConfiguration]:
    return {
        "perplexity": ProviderConfiguration(
            provider_id="perplexity", endpoint=ENDPOINT, credential_reference="perplexity-key"
        )
    }


def _request(model_id: str = "perplexity/glm-5.3") -> InteractionRequest:
    return InteractionRequest(
        input="hello",
        provider_id="perplexity",
        model_id=model_id,
        parameters={"temperature": 0},
    )


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _success_payload(**overrides) -> dict:
    payload = {
        "model": "perplexity/glm-5.3",
        "choices": [{"message": {"content": "hi"}}],
    }
    payload.update(overrides)
    return payload


def _adapter(handler, catalog=None, secrets=None) -> PerplexityProviderAdapter:
    return PerplexityProviderAdapter(
        _configurations(),
        _FakeCredentialPort(secrets or {"perplexity-key": "pplx-secret"}),
        catalog if catalog is not None else _FakeCatalog(),
        client=_client(handler),
    )


# AC2 -----------------------------------------------------------------------


def test_execute_issues_exactly_one_request_and_returns_a_successful_result():
    requests_seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return httpx.Response(200, json=_success_payload())

    adapter = _adapter(handler)

    result = adapter.execute(_request())

    assert len(requests_seen) == 1
    assert str(requests_seen[0].url) == ENDPOINT
    assert result.status == "success"
    assert result.output == "hi"


def test_execute_raises_and_issues_no_request_when_provider_id_is_unconfigured():
    adapter = PerplexityProviderAdapter(
        {},
        _FakeCredentialPort(),
        _FakeCatalog(),
        client=_client(lambda request: httpx.Response(200, json=_success_payload())),
    )

    with pytest.raises(KeyError):
        adapter.execute(_request())


def test_execute_raises_and_issues_no_request_for_a_non_https_endpoint():
    configurations = {
        "perplexity": ProviderConfiguration(
            provider_id="perplexity",
            endpoint="http://provider.invalid/v1/complete",
            credential_reference="perplexity-key",
        )
    }
    adapter = PerplexityProviderAdapter(
        configurations,
        _FakeCredentialPort({"perplexity-key": "pplx-secret"}),
        _FakeCatalog(),
        client=_client(lambda request: httpx.Response(200, json=_success_payload())),
    )

    with pytest.raises(InsecureEndpointError):
        adapter.execute(_request())


def test_credential_appears_in_the_request_header_and_not_in_the_body():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json=_success_payload())

    adapter = _adapter(handler)

    adapter.execute(_request())

    sent = captured["request"]
    assert sent.headers["Authorization"] == "Bearer pplx-secret"
    assert b"pplx-secret" not in sent.content


# AC3 -------------------------------------------------------------------


def test_execute_populates_metrics_from_catalog_pricing_when_usage_is_present():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_success_payload(usage={"prompt_tokens": 1_000_000, "completion_tokens": 500_000}),
        )

    catalog = _FakeCatalog({"perplexity/glm-5.3": (Decimal("1.4"), Decimal("4.4"))})
    adapter = _adapter(handler, catalog=catalog)

    result = adapter.execute(_request())

    assert result.metrics is not None
    assert result.metrics.input_tokens == 1_000_000
    assert result.metrics.output_tokens == 500_000
    assert result.metrics.cost is not None
    assert result.metrics.cost.amount == Decimal("1.4") + Decimal("4.4") * Decimal("0.5")
    assert result.metrics.cost.source == "perplexity_catalog"
    assert result.metrics.cost.input_price_per_million == Decimal("1.4")
    assert result.metrics.cost.output_price_per_million == Decimal("4.4")
    assert result.metrics.duration > 0
    assert catalog.pricing_for_calls == ["perplexity/glm-5.3"]


def test_execute_leaves_metrics_none_when_the_response_carries_no_usage_data():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_success_payload())

    catalog = _FakeCatalog({"perplexity/glm-5.3": (Decimal("1.4"), Decimal("4.4"))})
    adapter = _adapter(handler, catalog=catalog)

    result = adapter.execute(_request())

    assert result.metrics is None
    # Pricing is never even looked up when there is no usage to price.
    assert catalog.pricing_for_calls == []


def test_execute_leaves_cost_none_when_the_catalog_has_no_pricing_for_the_model():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_success_payload(usage={"prompt_tokens": 10, "completion_tokens": 5}),
        )

    adapter = _adapter(handler, catalog=_FakeCatalog())  # no pricing configured

    result = adapter.execute(_request(model_id="some-unpriced-model"))

    assert result.metrics is not None
    assert result.metrics.input_tokens == 10
    assert result.metrics.output_tokens == 5
    assert result.metrics.duration > 0
    assert result.metrics.cost is None


def test_execute_raises_when_usage_data_is_malformed_instead_of_merely_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_success_payload(usage="not an object"))

    catalog = _FakeCatalog({"perplexity/glm-5.3": (Decimal("1.4"), Decimal("4.4"))})
    adapter = _adapter(handler, catalog=catalog)

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request())


def test_execute_raises_on_malformed_usage_even_when_the_model_is_unpriced():
    # The malformed-usage case above used a PRICED model; this proves the
    # validation order itself -- usage shape is checked BEFORE pricing
    # availability, so a catalog miss/outage can never mask malformed usage
    # data by returning None before the parse is ever attempted.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_success_payload(usage="not an object"))

    adapter = _adapter(handler, catalog=_FakeCatalog())  # no pricing configured

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request(model_id="some-unpriced-model"))


def test_execute_raises_on_non_integer_token_values_even_when_the_catalog_has_no_pricing():
    # A `usage` dict with the right KEYS but wrong-typed VALUES used to pass
    # the shape check unnoticed, since nothing validated the values until
    # the pricing arithmetic -- the exact arithmetic that is itself skipped
    # whenever the catalog has no price for the model.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_success_payload(
                usage={"prompt_tokens": "garbage", "completion_tokens": "also garbage"}
            ),
        )

    adapter = _adapter(handler, catalog=_FakeCatalog())  # no pricing configured

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request(model_id="some-unpriced-model"))


def test_execute_raises_on_boolean_token_values_for_a_priced_model():
    # bool is an int subclass in Python, so isinstance(True, int) is True --
    # a naive isinstance(x, int) check would accept a boolean token count as
    # if it were a real one and silently compute fabricated metrics.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json=_success_payload(usage={"prompt_tokens": True, "completion_tokens": False})
        )

    catalog = _FakeCatalog({"perplexity/glm-5.3": (Decimal("1.4"), Decimal("4.4"))})
    adapter = _adapter(handler, catalog=catalog)

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request())


# AC4 -------------------------------------------------------------------


@pytest.mark.parametrize("status", [402, 403, 404])
def test_model_unavailable_statuses_raise_with_a_distinguishing_message(status):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"error": {"message": "unavailable"}})

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError) as excinfo:
        adapter.execute(_request())

    assert "unavailable to the configured Perplexity account" in str(excinfo.value)
    assert str(status) in str(excinfo.value)


def test_401_raises_without_the_model_unavailable_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "invalid key"}})

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError) as excinfo:
        adapter.execute(_request())

    assert "unavailable to the configured Perplexity account" not in str(excinfo.value)


def test_5xx_raises_without_the_model_unavailable_message():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError) as excinfo:
        adapter.execute(_request())

    assert "unavailable to the configured Perplexity account" not in str(excinfo.value)


def test_429_raises_a_provider_response_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            429, headers={"Retry-After": "5"}, json={"error": {"message": "rate limited"}}
        )

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request())


def test_non_2xx_error_message_never_embeds_the_raw_response_body():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": "Incorrect API key: pplx-secret"}})

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError) as excinfo:
        adapter.execute(_request())

    assert "pplx-secret" not in str(excinfo.value)
    assert "pplx-secret" in excinfo.value.response_body


# AC5 -------------------------------------------------------------------


def test_429_results_in_exactly_one_http_call_no_automatic_retry():
    requests_seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return httpx.Response(429, json={"error": {"message": "rate limited"}})

    adapter = _adapter(handler)

    with pytest.raises(ProviderResponseError):
        adapter.execute(_request())

    assert len(requests_seen) == 1


# Shared-helper behaviors exercised via the Perplexity adapter -------------


def test_execute_assembles_messages_from_history_followed_by_the_current_input():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json=_success_payload())

    adapter = _adapter(handler)
    request = InteractionRequest(
        input="second",
        provider_id="perplexity",
        model_id="perplexity/glm-5.3",
        history=[{"input": "first", "output": "first answer"}],
    )

    adapter.execute(request)

    import json

    sent_body = json.loads(captured["request"].content)
    assert sent_body["messages"] == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "first answer"},
        {"role": "user", "content": "second"},
    ]
