import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from api.composition import Composition
from api.handlers import Handlers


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
    yield composition
    for provider_id in composition.providers:
        try:
            composition.credentials.delete(composition.providers[provider_id].credential_reference)
        except LookupError:
            pass


@pytest.fixture
def handlers(composition):
    return Handlers(composition)
