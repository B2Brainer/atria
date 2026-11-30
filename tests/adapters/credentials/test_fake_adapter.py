"""FakeCredentialAdapter's own contract — exercised directly (not via the
platform-selecting `adapter` fixture) so these pass on every CI platform
regardless of which real adapter that fixture would otherwise resolve to.
"""

import pytest
from adapters.credentials.fake import FakeCredentialAdapter
from core.ports.credentials import CredentialNotFoundError


def test_store_then_get_returns_same_secret():
    fake = FakeCredentialAdapter()
    fake.store("ref-1", "super-secret")

    assert fake.get("ref-1") == "super-secret"


def test_delete_then_get_raises():
    fake = FakeCredentialAdapter()
    fake.store("ref-2", "secret")
    fake.delete("ref-2")

    with pytest.raises(CredentialNotFoundError):
        fake.get("ref-2")


def test_get_for_never_stored_reference_raises():
    fake = FakeCredentialAdapter()

    with pytest.raises(CredentialNotFoundError):
        fake.get("never-stored-reference")


def test_delete_for_never_stored_reference_raises():
    fake = FakeCredentialAdapter()

    with pytest.raises(CredentialNotFoundError):
        fake.delete("never-stored-reference")
