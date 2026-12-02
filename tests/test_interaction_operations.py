"""Acceptance criteria 3, 4: InteractionManagement.initiate() against fakes for all three ports."""

from uuid import uuid4

import pytest
from core.interaction.models import InteractionRequest, InteractionResult, ProviderConfiguration
from core.interaction.operations import InteractionManagement
from core.records.operations import InteractionRecordManagement
from tests.fakes import FakeAIProviderPort, FakeCredentialPort, FakePersistencePort

_PROVIDERS = {
    "anthropic": ProviderConfiguration(
        provider_id="anthropic",
        endpoint="https://example.invalid/v1/complete",
        credential_reference="anthropic",
    )
}


def _request() -> InteractionRequest:
    return InteractionRequest(input="hi", provider_id="anthropic", model_id="claude")


def test_initiate_returns_a_record_matching_the_request_and_provider_result():
    expected_result = InteractionResult(output="hello back", status="success")
    provider = FakeAIProviderPort(expected_result)
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)
    request = _request()

    record = interaction.initiate(request)

    assert record.request == request
    assert record.result == expected_result


def test_initiate_isolates_the_record_from_later_mutation_of_the_original_request():
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)
    request = _request()

    record = interaction.initiate(request)
    request.parameters["mutated"] = True

    # A clean interaction must not carry state back from the original request
    # object: the stored record's request is an isolated copy, not a shared
    # reference that a later mutation of the caller's object could corrupt.
    assert "mutated" not in record.request.parameters


def test_initiate_fetches_the_credential_before_invoking_the_provider():
    call_log: list[str] = []
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"), call_log)
    credentials = FakeCredentialPort(call_log)
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    interaction.initiate(_request())

    # A shared call log across both fakes is what actually proves ORDER, not just
    # that each was called: asserting get_calls/received_requests independently
    # (as before) passes even if execute() ran before credentials.get().
    assert call_log == ["credentials.get", "provider.execute"]
    assert credentials.get_calls == ["anthropic"]
    assert len(provider.received_requests) == 1


def test_initiate_registers_the_assembled_record_with_record_management():
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    interaction = InteractionManagement(cycle_id, provider, credentials, records, _PROVIDERS)

    record = interaction.initiate(_request())

    assert persistence.get(record.id) == record
    assert record.cycle_id == cycle_id


def test_successive_initiate_calls_assign_increasing_sequence_within_the_cycle():
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    first = interaction.initiate(_request())
    second = interaction.initiate(_request())

    assert first.sequence == 1
    assert second.sequence == 2


def test_first_interaction_in_a_cycle_carries_no_inherited_history():
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    interaction.initiate(_request())

    assert provider.received_requests[0].history == []


def test_second_interaction_in_the_same_cycle_inherits_the_first_ones_context():
    provider = FakeAIProviderPort(InteractionResult(output="first answer", status="success"))
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    interaction.initiate(
        InteractionRequest(input="first", provider_id="anthropic", model_id="claude")
    )
    interaction.initiate(
        InteractionRequest(input="second", provider_id="anthropic", model_id="claude")
    )

    second_request = provider.received_requests[1]
    assert len(second_request.history) == 1
    assert second_request.history[0].input == "first"
    assert second_request.history[0].output == "first answer"


def test_returned_and_persisted_records_document_each_ones_own_supplied_history():
    # AC4: record completeness must be asserted on the InteractionRecord
    # itself (what get()/list_by_cycle() return), not only on what the
    # provider happened to receive.
    provider = FakeAIProviderPort(InteractionResult(output="first answer", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    interaction = InteractionManagement(cycle_id, provider, credentials, records, _PROVIDERS)

    first = interaction.initiate(
        InteractionRequest(input="first", provider_id="anthropic", model_id="claude")
    )
    second = interaction.initiate(
        InteractionRequest(input="second", provider_id="anthropic", model_id="claude")
    )

    cycle_records = records.list_by_cycle(cycle_id)
    assert cycle_records[0].request.history == []
    assert cycle_records[1].request.history[0].input == "first"
    assert cycle_records[1].request.history[0].output == "first answer"

    assert records.get(first.id).request.history == []
    assert records.get(second.id).request.history[0].input == "first"


def test_interactions_in_a_different_cycle_never_inherit_another_cycles_context():
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    first_cycle = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)
    second_cycle = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    first_cycle.initiate(_request())
    second_cycle.initiate(_request())

    assert provider.received_requests[1].history == []


def test_interleaved_cycles_each_keep_only_their_own_accumulated_history():
    # Review findings r1-1/r1-6 (interleaved order) and r2-0/r2-1 (multi-turn
    # accumulation, and cycle B's own history, not just cycle A's): an
    # interleaved A1/B1/A2/B2 sequence proves each cycle accumulates only its
    # own turns, in order, regardless of the other cycle's interleaved activity.
    provider = FakeAIProviderPort(InteractionResult(output="answer", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_a = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)
    cycle_b = InteractionManagement(uuid4(), provider, credentials, records, _PROVIDERS)

    cycle_a.initiate(InteractionRequest(input="a1", provider_id="anthropic", model_id="claude"))
    cycle_b.initiate(InteractionRequest(input="b1", provider_id="anthropic", model_id="claude"))
    cycle_a.initiate(InteractionRequest(input="a2", provider_id="anthropic", model_id="claude"))
    cycle_b.initiate(InteractionRequest(input="b2", provider_id="anthropic", model_id="claude"))

    a2_request, b2_request = provider.received_requests[2], provider.received_requests[3]
    assert [turn.input for turn in a2_request.history] == ["a1"]
    assert [turn.input for turn in b2_request.history] == ["b1"]


_TWO_PROVIDERS = {
    **_PROVIDERS,
    "openai": ProviderConfiguration(
        provider_id="openai",
        endpoint="https://example.invalid/v1/chat",
        credential_reference="openai",
    ),
}


def test_switching_provider_and_model_mid_cycle_preserves_history_and_records_the_switch():
    # AI Model Selection increment, AC7: _prepare_clean_interaction() already
    # discards each prior turn's provider_id/model_id, and _select_provider()
    # applies only the CURRENT request's provider_id/model_id — this test
    # locks in that existing behavior across an actual mid-cycle switch.
    provider = FakeAIProviderPort(InteractionResult(output="first answer", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    interaction = InteractionManagement(cycle_id, provider, credentials, records, _TWO_PROVIDERS)

    first = interaction.initiate(
        InteractionRequest(input="first", provider_id="anthropic", model_id="claude")
    )
    second = interaction.initiate(
        InteractionRequest(input="second", provider_id="openai", model_id="gpt-4o-mini")
    )

    second_request = provider.received_requests[1]
    assert len(second_request.history) == 1
    assert second_request.history[0].input == "first"
    assert second_request.history[0].output == "first answer"
    # InteractionTurn structurally carries only input/output -- no
    # provider_id/model_id field exists for a history turn to leak through.
    assert set(type(second_request.history[0]).model_fields) == {"input", "output"}

    stored_first = records.get(first.id)
    stored_second = records.get(second.id)
    assert stored_first.request.provider_id == "anthropic"
    assert stored_first.request.model_id == "claude"
    assert stored_second.request.provider_id == "openai"
    assert stored_second.request.model_id == "gpt-4o-mini"


_THREE_PROVIDERS = {
    **_TWO_PROVIDERS,
    "perplexity": ProviderConfiguration(
        provider_id="perplexity",
        endpoint="https://example.invalid/orchestrator/v1/chat/completions",
        credential_reference="perplexity",
    ),
}


def test_switching_openai_perplexity_openai_mid_cycle_preserves_history_and_records_each_switch():
    # Expansion 05 AC15: contextual continuity when switching from OpenAI to
    # Perplexity and back to OpenAI within one AIUsageCycle. At this layer,
    # InteractionManagement is already provider-agnostic (it takes a single
    # AIProviderPort and applies the CURRENT request's provider_id/model_id
    # independently each call) -- this test locks in that existing behavior
    # across an actual three-step OpenAI/Perplexity/OpenAI switch rather than
    # building new mechanism.
    provider = FakeAIProviderPort(InteractionResult(output="answer", status="success"))
    credentials = FakeCredentialPort()
    persistence = FakePersistencePort()
    records = InteractionRecordManagement(persistence)
    cycle_id = uuid4()
    interaction = InteractionManagement(cycle_id, provider, credentials, records, _THREE_PROVIDERS)

    first = interaction.initiate(
        InteractionRequest(input="first", provider_id="openai", model_id="gpt-4o-mini")
    )
    second = interaction.initiate(
        InteractionRequest(
            input="second", provider_id="perplexity", model_id="perplexity/glm-5.3"
        )
    )
    third = interaction.initiate(
        InteractionRequest(input="third", provider_id="openai", model_id="gpt-4o-mini")
    )

    second_request, third_request = provider.received_requests[1], provider.received_requests[2]
    assert [turn.input for turn in second_request.history] == ["first"]
    assert [turn.input for turn in third_request.history] == ["first", "second"]

    stored_first, stored_second, stored_third = (
        records.get(first.id),
        records.get(second.id),
        records.get(third.id),
    )
    assert stored_first.request.provider_id == "openai"
    assert stored_second.request.provider_id == "perplexity"
    assert stored_second.request.model_id == "perplexity/glm-5.3"
    assert stored_third.request.provider_id == "openai"


def test_first_interaction_in_a_cycle_through_perplexity_carries_no_inherited_history():
    # Expansion 05 AC14: Clean Interaction through Perplexity is identical to
    # the existing OpenAI-only Clean Interaction behavior -- no provider-
    # specific code exists in _prepare_clean_interaction, and none should be
    # added.
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"))
    credentials = FakeCredentialPort()
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, _THREE_PROVIDERS)

    interaction.initiate(
        InteractionRequest(input="hi", provider_id="perplexity", model_id="perplexity/glm-5.3")
    )

    assert provider.received_requests[0].history == []


def test_initiate_through_a_real_perplexity_adapter_records_the_selected_model_accurately():
    # Expansion 05 AC13 (non-network path): end-to-end selection/execution
    # through the real PerplexityProviderAdapter (mocked HTTP transport, no
    # live network) wired into InteractionManagement, proving the assembled
    # InteractionRecord accurately carries provider_id="perplexity" and the
    # exact selected model_id end to end, not just at the fake-provider layer.
    import httpx
    from adapters.providers.perplexity_adapter import PerplexityProviderAdapter

    class _FakeCatalog:
        def pricing_for(self, model_id):
            return None

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, json={"choices": [{"message": {"content": "hi from perplexity"}}]}
        )

    adapter = PerplexityProviderAdapter(
        _THREE_PROVIDERS,
        FakeCredentialPort(),
        _FakeCatalog(),
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(
        uuid4(), adapter, FakeCredentialPort(), records, _THREE_PROVIDERS
    )

    record = interaction.initiate(
        InteractionRequest(input="hi", provider_id="perplexity", model_id="perplexity/glm-5.3")
    )

    assert record.request.provider_id == "perplexity"
    assert record.request.model_id == "perplexity/glm-5.3"
    assert record.result.output == "hi from perplexity"


def test_initiate_raises_before_invoking_the_provider_when_provider_id_is_unconfigured():
    call_log: list[str] = []
    provider = FakeAIProviderPort(InteractionResult(output="ok", status="success"), call_log)
    credentials = FakeCredentialPort(call_log)
    records = InteractionRecordManagement(FakePersistencePort())
    interaction = InteractionManagement(uuid4(), provider, credentials, records, {})
    request = InteractionRequest(input="hi", provider_id="unknown", model_id="claude")

    with pytest.raises(KeyError):
        interaction.initiate(request)

    assert call_log == []
