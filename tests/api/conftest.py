import httpx
import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from api.composition import Composition
from api.handlers import Handlers


def _always_accept(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})


@pytest.fixture
def composition(tmp_path, monkeypatch):
    # A real, OS-native CredentialPort is darwin/win32-only (see
    # tests/adapters/credentials/), so these API-layer tests — which only
    # exercise `api/`'s wiring and dispatch, not the real credential store
    # itself — are injected with the in-memory fake (preserving the same
    # store/get/delete contract, including failure semantics) to run on
    # every platform, including Linux CI.
    monkeypatch.setenv("ATRIA_DB_PATH", str(tmp_path / "atria.sqlite3"))
    composition = Composition(credentials=FakeCredentialAdapter())
    # set_credential (Settings Refinement expansion) validates against the
    # real provider as a side effect; most existing tests here call it only
    # to satisfy a credential-presence precondition before testing something
    # else entirely (initiate() tests swap composition.provider_adapter for
    # a FakeAIProviderPort only afterward). The real provider_adapter/
    # perplexity_adapter instances stay real (test_composition_wires_real_adapters
    # asserts this), but their HTTP transport is swapped for one that always
    # accepts, so that interim validation call never reaches the real network.
    mock_client = httpx.Client(transport=httpx.MockTransport(_always_accept))
    composition.provider_adapter._client = mock_client
    composition.perplexity_adapter._client = mock_client
    yield composition
    mock_client.close()
    for provider_id in composition.providers:
        try:
            composition.credentials.delete(composition.providers[provider_id].credential_reference)
        except LookupError:
            pass


@pytest.fixture
def handlers(composition):
    return Handlers(composition)
