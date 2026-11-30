import uuid

import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from adapters.credentials.select import UnsupportedPlatformError, real_credential_adapter
from core.ports.credentials import CredentialNotFoundError

TEST_SERVICE_PREFIX = "com.atria.credentials.test"


@pytest.fixture
def service():
    return f"{TEST_SERVICE_PREFIX}.{uuid.uuid4().hex[:8]}"


@pytest.fixture
def adapter(service):
    # A real, OS-native CredentialPort exists only for darwin/win32; on any
    # other platform (e.g. Linux CI) the contract tests in test_adapter.py
    # run against the in-memory fake instead of being skipped outright.
    try:
        return real_credential_adapter(service)
    except UnsupportedPlatformError:
        return FakeCredentialAdapter()


@pytest.fixture
def cleanup(adapter):
    created: list[str] = []
    yield created
    for reference in created:
        try:
            adapter.delete(reference)
        except CredentialNotFoundError:
            pass  # already deleted by the test itself — expected, not a leak
