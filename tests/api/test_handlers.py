"""Acceptance criteria 1, 2, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15: `api/`'s seven operations."""

import json
import uuid

import pytest
from api.handlers import dispatch_table
from api.rpc import RpcDispatcher
from core.interaction.models import ExecutionMetrics, InteractionResult
from tests.fakes import FakeAIProviderPort


def test_dispatch_table_covers_exactly_the_established_operations(handlers):
    # A literal expected set, independent of OPERATIONS: comparing against
    # OPERATIONS itself would be true by construction of dispatch_table and
    # would never catch an accidental addition/removal to OPERATIONS.
    expected = {
        "initiate",
        "get",
        "list_by_cycle",
        "list_cycles",
        "list_models",
        "set_credential",
        "get_credential_status",
        "remove_credential",
    }

    table = dispatch_table(handlers)

    assert set(table.keys()) == expected
    assert all(callable(fn) for fn in table.values())


def test_list_models_returns_the_available_catalog(handlers):
    import json

    from adapters.providers.catalog import AVAILABLE_MODELS

    models = handlers.list_models()

    assert models == [json.loads(model.model_dump_json()) for model in AVAILABLE_MODELS]


def test_list_models_omits_perplexity_when_no_credential_is_configured(handlers):
    # Expansion 05 AC8: list_models() never raises for an unconfigured
    # Perplexity credential -- it degrades to "OpenAI only".
    from adapters.providers.catalog import AVAILABLE_MODELS

    models = handlers.list_models()

    assert {m["provider_id"] for m in models} == {
        m.provider_id for m in AVAILABLE_MODELS
    }
    assert not any(m["provider_id"] == "perplexity" for m in models)


def test_list_models_merges_a_live_perplexity_catalog_when_configured(composition, handlers):
    from decimal import Decimal

    from adapters.providers.perplexity_catalog import CatalogModel

    class _FakeCatalog:
        def list_models(self):
            return [
                CatalogModel(
                    model_id="perplexity/glm-5.3",
                    display_name="Glm-5.3",
                    pricing=(Decimal("1.4"), Decimal("4.4")),
                )
            ]

    composition.perplexity_catalog = _FakeCatalog()

    models = handlers.list_models()

    perplexity_entries = [m for m in models if m["provider_id"] == "perplexity"]
    assert perplexity_entries == [
        {
            "provider_id": "perplexity",
            "model_id": "perplexity/glm-5.3",
            "display_name": "Glm-5.3",
            "context_window": None,
        }
    ]


def test_list_models_omits_perplexity_when_the_live_catalog_fetch_fails(composition, handlers):
    from adapters.providers.perplexity_catalog import PerplexityCatalogError

    class _FailingCatalog:
        def list_models(self):
            raise PerplexityCatalogError("unreachable")

    composition.perplexity_catalog = _FailingCatalog()

    models = handlers.list_models()

    assert not any(m["provider_id"] == "perplexity" for m in models)


def test_list_models_degrades_rather_than_raising_on_a_misconfigured_models_endpoint(
    composition, handlers
):
    # Regression: the real PerplexityCatalogClient used against an http://
    # models endpoint must raise PerplexityCatalogError (never the
    # underlying InsecureEndpointError) so this handler's existing
    # no-argument, always-succeeds contract holds even on misconfiguration.
    composition.providers["perplexity"].endpoint = "http://provider.invalid/v1/chat/completions"
    composition.perplexity_catalog._models_endpoint = "http://provider.invalid/v1/models"
    handlers.set_credential("perplexity", "pplx-secret")

    models = handlers.list_models()

    assert not any(m["provider_id"] == "perplexity" for m in models)


def test_composition_wires_real_adapters(composition):
    from adapters.credentials.fake import FakeCredentialAdapter
    from adapters.persistence.adapter import PersistenceAdapter
    from adapters.providers.adapter import AIProviderAdapter

    # Increment A: this fixture injects the in-memory fake CredentialPort
    # (see tests/api/conftest.py) so this suite runs on every platform, not
    # just darwin/win32; persistence and the provider adapter remain real.
    assert isinstance(composition.credentials, FakeCredentialAdapter)
    assert isinstance(composition.persistence, PersistenceAdapter)
    assert isinstance(composition.provider_adapter, AIProviderAdapter)


def test_composition_default_construction_selects_the_real_platform_credential_adapter(
    tmp_path, monkeypatch
):
    # Unlike the `composition` fixture above (which injects the fake so the
    # rest of this suite runs on every platform), this test exercises
    # `Composition()`'s actual default (no-override) constructor path — the
    # one real production code takes — so that path keeps executable
    # regression coverage rather than only AC1's static inspection.
    #
    # Two invariants this must never violate (caught in review, both real):
    # (1) the platform check MUST happen before constructing Composition() —
    #     real_credential_adapter() raises RuntimeError outright on a
    #     platform with no real adapter (e.g. Linux CI), which would error
    #     this test rather than skip it;
    #     (2) a real adapter constructed here MUST use a test-scoped
    #     namespace, never the production default — otherwise its cleanup
    #     could delete a developer's real, already-stored credentials.
    import sys
    import uuid

    if sys.platform not in ("darwin", "win32"):
        pytest.skip("no real CredentialPort implementation for this platform")

    from api.composition import Composition

    monkeypatch.setenv("ATRIA_DB_PATH", str(tmp_path / "atria.sqlite3"))
    monkeypatch.setenv(
        "ATRIA_KEYCHAIN_SERVICE", f"com.atria.credentials.test.{uuid.uuid4().hex[:8]}"
    )
    monkeypatch.delenv("ATRIA_CREDENTIALS_BACKEND", raising=False)

    composition = Composition()
    try:
        if sys.platform == "darwin":
            from adapters.credentials.macos_adapter import MacOSCredentialAdapter

            assert isinstance(composition.credentials, MacOSCredentialAdapter)
        else:
            from adapters.credentials.windows_adapter import WindowsCredentialAdapter

            assert isinstance(composition.credentials, WindowsCredentialAdapter)
    finally:
        for provider_id in composition.providers:
            try:
                composition.credentials.delete(
                    composition.providers[provider_id].credential_reference
                )
            except LookupError:
                pass


def test_initiate_reaches_core_and_returns_serialized_record(handlers, composition):
    handlers.set_credential("openai", "test-value")
    fake_provider = FakeAIProviderPort(
        InteractionResult(
            output="hi",
            status="success",
            metrics=ExecutionMetrics(input_tokens=1, output_tokens=2, duration=0.1, cost="0.01"),
        )
    )
    composition.provider_adapter = fake_provider
    cycle_id = str(uuid.uuid4())

    record = handlers.initiate(
        {"input": "hello", "provider_id": "openai", "model_id": "gpt-4o-mini", "parameters": {}},
        cycle_id,
    )

    assert record["result"]["output"] == "hi"
    assert record["result"]["metrics"]["input_tokens"] == 1
    assert fake_provider.received_requests[0].input == "hello"
    assert record["cycle_id"] == cycle_id


def test_initiate_with_result_metrics_none_serializes_as_none(handlers, composition):
    handlers.set_credential("openai", "test-value")
    fake_provider = FakeAIProviderPort(
        InteractionResult(output="hi", status="success", metrics=None)
    )
    composition.provider_adapter = fake_provider

    record = handlers.initiate(
        {"input": "hello", "provider_id": "openai", "model_id": "gpt-4o-mini", "parameters": {}},
        str(uuid.uuid4()),
    )

    assert record["result"]["metrics"] is None


def test_get_and_list_by_cycle_round_trip(handlers, composition):
    handlers.set_credential("openai", "test-value")
    fake_provider = FakeAIProviderPort(InteractionResult(output="hi", status="success"))
    composition.provider_adapter = fake_provider
    cycle_id = str(uuid.uuid4())
    record = handlers.initiate(
        {"input": "hello", "provider_id": "openai", "model_id": "gpt-4o-mini", "parameters": {}},
        cycle_id,
    )

    fetched = handlers.get(record["id"])
    listed = handlers.list_by_cycle(cycle_id)

    assert fetched == record
    assert listed == [record]


def test_list_cycles_discovers_new_conversation_only_after_first_save(handlers, composition):
    assert handlers.list_cycles() == []
    handlers.set_credential("openai", "test-value")

    fake_provider = FakeAIProviderPort(InteractionResult(output="hi", status="success"))
    composition.provider_adapter = fake_provider
    cycle_id = str(uuid.uuid4())
    handlers.initiate(
        {"input": "hello", "provider_id": "openai", "model_id": "gpt-4o-mini", "parameters": {}},
        cycle_id,
    )

    assert handlers.list_cycles() == [cycle_id]


def test_set_get_status_and_remove_credential_round_trip(handlers):
    status_before = handlers.get_credential_status("openai")
    assert status_before == {
        "configured": False,
        "status": "not_configured",
        "masked_preview": None,
    }

    handlers.set_credential("openai", "test-value-abcd1234")

    status_after = handlers.get_credential_status("openai")
    assert status_after["configured"] is True
    assert status_after["status"] == "configured"
    assert status_after["masked_preview"].endswith("1234")
    assert "test-value-abcd1234" not in status_after["masked_preview"]

    handlers.remove_credential("openai")

    assert handlers.get_credential_status("openai") == {
        "configured": False,
        "status": "not_configured",
        "masked_preview": None,
    }


def test_remove_credential_is_idempotent_when_not_configured(handlers):
    assert handlers.remove_credential("openai") == {"success": True}


def test_set_credential_never_returns_the_secret(handlers):
    result = handlers.set_credential("openai", "test-super-secret-value")

    assert result == {"success": True}
    assert "test-super-secret-value" not in str(result)


def test_set_credential_calls_store_exactly_once_with_the_unchanged_value(handlers, composition):
    calls: list[tuple[str, str]] = []
    original_store = composition.credentials.store

    def spying_store(reference: str, secret: str) -> None:
        calls.append((reference, secret))
        original_store(reference, secret)

    composition.credentials.store = spying_store

    handlers.set_credential("openai", "test-exact-once-value")

    expected_reference = composition.providers["openai"].credential_reference
    assert calls == [(expected_reference, "test-exact-once-value")]


SECRET = "test-wire-inspection-secret-value"


def _dispatch_over_the_wire(handlers) -> RpcDispatcher:
    return RpcDispatcher(dispatch_table(handlers))


def test_full_credentialed_initiate_round_trip_never_puts_the_secret_on_the_wire(
    handlers, composition
):
    dispatcher = _dispatch_over_the_wire(handlers)
    dispatcher.dispatch(
        {"id": 1, "method": "set_credential", "params": {"provider_id": "openai", "secret": SECRET}}
    )

    composition.provider_adapter = FakeAIProviderPort(
        InteractionResult(
            output="hi",
            status="success",
            metrics=ExecutionMetrics(input_tokens=1, output_tokens=2, duration=0.1, cost="0.01"),
        )
    )
    cycle_id = str(uuid.uuid4())

    initiate_response = dispatcher.dispatch(
        {
            "id": 2,
            "method": "initiate",
            "params": {
                "request": {
                    "input": "hello",
                    "provider_id": "openai",
                    "model_id": "gpt-4o-mini",
                    "parameters": {},
                },
                "cycle_id": cycle_id,
            },
        }
    )
    get_response = dispatcher.dispatch(
        {"id": 3, "method": "get", "params": {"record_id": initiate_response["result"]["id"]}}
    )
    list_response = dispatcher.dispatch(
        {"id": 4, "method": "list_by_cycle", "params": {"cycle_id": cycle_id}}
    )

    for response in (initiate_response, get_response, list_response):
        wire_text = json.dumps(response)
        assert SECRET not in wire_text
        assert "Bearer" not in wire_text


def test_credential_status_and_remove_payloads_never_put_the_secret_on_the_wire(
    handlers, composition
):
    dispatcher = _dispatch_over_the_wire(handlers)
    dispatcher.dispatch(
        {"id": 1, "method": "set_credential", "params": {"provider_id": "openai", "secret": SECRET}}
    )

    status_response = dispatcher.dispatch(
        {"id": 2, "method": "get_credential_status", "params": {"provider_id": "openai"}}
    )
    remove_response = dispatcher.dispatch(
        {"id": 3, "method": "remove_credential", "params": {"provider_id": "openai"}}
    )

    for response in (status_response, remove_response):
        assert SECRET not in json.dumps(response)
