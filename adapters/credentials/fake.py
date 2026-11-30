"""FakeCredentialAdapter — an in-memory CredentialPort double for tests.

Used wherever a test (or test environment) must exercise `CredentialPort`
callers without a real, OS-native credential store available or desired —
in particular, to run the API/integration test layer on platforms without a
real adapter under test. It preserves the same observable contract as the
real adapters, including failure semantics: a missing or deleted reference
raises `CredentialNotFoundError`, never a falsy/empty default.
"""

from __future__ import annotations

from core.ports.credentials import CredentialNotFoundError, CredentialPort


class FakeCredentialAdapter(CredentialPort):
    def __init__(self) -> None:
        self._store: dict[str, str] = {}

    def get(self, reference: str) -> str:
        try:
            return self._store[reference]
        except KeyError:
            raise CredentialNotFoundError(
                f"No stored credential for reference {reference!r}"
            ) from None

    def store(self, reference: str, secret: str) -> None:
        self._store[reference] = secret

    def delete(self, reference: str) -> None:
        try:
            del self._store[reference]
        except KeyError:
            raise CredentialNotFoundError(
                f"No stored credential for reference {reference!r}"
            ) from None
