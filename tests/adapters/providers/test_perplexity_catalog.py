"""Expansion 05 AC6-AC7: PerplexityCatalogClient against a controlled HTTPX transport."""

from decimal import Decimal

import httpx
import pytest
from adapters.providers.perplexity_catalog import PerplexityCatalogClient, PerplexityCatalogError
from core.interaction.models import ProviderConfiguration
from core.ports.credentials import CredentialPort

MODELS_ENDPOINT = "https://provider.invalid/v1/models"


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


def _configurations() -> dict[str, ProviderConfiguration]:
    return {
        "perplexity": ProviderConfiguration(
            provider_id="perplexity",
            endpoint="https://provider.invalid/v1/complete",
            credential_reference="perplexity-key",
        )
    }


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _catalog_client(handler, secrets=None) -> PerplexityCatalogClient:
    if secrets is None:
        secrets = {"perplexity-key": "pplx-secret"}
    return PerplexityCatalogClient(
        _configurations(),
        _FakeCredentialPort(secrets),
        MODELS_ENDPOINT,
        client=_client(handler),
    )


# AC6 -------------------------------------------------------------------


def test_list_models_parses_id_display_name_and_pricing():
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == MODELS_ENDPOINT
        assert request.headers["Authorization"] == "Bearer pplx-secret"
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {
                        "id": "perplexity/glm-5.3",
                        "object": "model",
                        "owned_by": "perplexity",
                        "pricing": {
                            "input": 1.4,
                            "output": 4.4,
                            "cache_read": 0.26,
                            "unit": "usd_per_1m_tokens",
                        },
                    },
                    {
                        "id": "anthropic/claude-sonnet-5",
                        "object": "model",
                        "owned_by": "perplexity",
                        "pricing": {"input": 3, "output": 15, "unit": "usd_per_1m_tokens"},
                    },
                ],
            },
        )

    client = _catalog_client(handler)

    models = client.list_models()

    assert [m.model_id for m in models] == ["perplexity/glm-5.3", "anthropic/claude-sonnet-5"]
    glm, claude = models
    assert glm.display_name == "Glm-5.3"
    assert glm.pricing == (Decimal("1.4"), Decimal("4.4"))
    assert claude.display_name == "Claude-Sonnet-5"
    assert claude.pricing == (Decimal("3"), Decimal("15"))


def test_list_models_leaves_pricing_none_for_an_entry_with_no_pricing_object():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"object": "list", "data": [{"id": "perplexity/kimi-k3", "object": "model"}]},
        )

    client = _catalog_client(handler)

    [model] = client.list_models()

    assert model.pricing is None


def test_pricing_for_returns_the_matching_models_pricing():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "object": "list",
                "data": [
                    {"id": "perplexity/glm-5.3", "pricing": {"input": 1.4, "output": 4.4}},
                ],
            },
        )

    client = _catalog_client(handler)

    assert client.pricing_for("perplexity/glm-5.3") == (Decimal("1.4"), Decimal("4.4"))
    assert client.pricing_for("unknown/model") is None


# AC7 -------------------------------------------------------------------


def test_list_models_raises_when_no_credential_is_configured():
    client = _catalog_client(
        lambda request: httpx.Response(200, json={"object": "list", "data": []}), secrets={}
    )

    with pytest.raises(PerplexityCatalogError):
        client.list_models()


def test_list_models_raises_on_a_non_success_http_response():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError):
        client.list_models()


def test_list_models_raises_when_the_response_body_cannot_be_parsed():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError):
        client.list_models()


def test_list_models_raises_when_an_entry_is_missing_an_id():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"object": "list", "data": [{"object": "model"}]})

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError):
        client.list_models()


def test_pricing_for_returns_none_instead_of_raising_on_any_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "boom"}})

    client = _catalog_client(handler)

    assert client.pricing_for("perplexity/glm-5.3") is None


def test_network_failure_exception_carries_no_chained_request_with_the_credential():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError) as excinfo:
        client.list_models()

    assert excinfo.value.__cause__ is None
    assert excinfo.value.__context__ is None


def test_parse_error_exception_carries_no_chained_raw_response_body():
    # A json.JSONDecodeError's .doc attribute holds the FULL raw response
    # text that failed to parse -- chaining it (via `from exc`, or implicitly
    # via __context__) would carry that raw body on the raised
    # PerplexityCatalogError's exception chain.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json, contains pplx-secret too")

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError) as excinfo:
        client.list_models()

    assert excinfo.value.__cause__ is None
    assert excinfo.value.__context__ is None


def test_malformed_entry_exception_carries_no_chained_context():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"object": "list", "data": [{"object": "model"}]})

    client = _catalog_client(handler)

    with pytest.raises(PerplexityCatalogError) as excinfo:
        client.list_models()

    assert excinfo.value.__cause__ is None
    assert excinfo.value.__context__ is None


def test_list_models_raises_and_issues_no_request_for_a_non_https_models_endpoint():
    # Raises PerplexityCatalogError -- NOT the underlying InsecureEndpointError
    # -- so this failure stays inside the single exception family pricing_for()
    # and api/handlers.py's list_models() depend on to degrade uniformly
    # (never raise further) on ANY catalog failure, including a misconfigured
    # endpoint.
    requests_seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests_seen.append(request)
        return httpx.Response(200, json={"object": "list", "data": []})

    client = PerplexityCatalogClient(
        _configurations(),
        _FakeCredentialPort({"perplexity-key": "pplx-secret"}),
        "http://provider.invalid/v1/models",
        client=_client(handler),
    )

    with pytest.raises(PerplexityCatalogError):
        client.list_models()

    assert requests_seen == []


def test_pricing_for_degrades_to_none_rather_than_raising_on_a_non_https_models_endpoint():
    # The regression this closes: InsecureEndpointError previously escaped
    # pricing_for()'s try/except PerplexityCatalogError, so a misconfigured
    # endpoint would raise mid-_derive_metrics and discard an already-
    # successful chat completion's result entirely.
    client = PerplexityCatalogClient(
        _configurations(),
        _FakeCredentialPort({"perplexity-key": "pplx-secret"}),
        "http://provider.invalid/v1/models",
        client=_client(lambda request: httpx.Response(200, json={"object": "list", "data": []})),
    )

    assert client.pricing_for("perplexity/glm-5.3") is None
