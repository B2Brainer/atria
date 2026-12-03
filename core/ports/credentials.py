"""CredentialPort — the boundary between the application core and secure credential storage."""

from abc import ABC, abstractmethod


class CredentialNotFoundError(LookupError):
    """Raised by any CredentialPort implementation when `reference` has no stored secret."""


class CredentialAccessError(RuntimeError):
    """Raised by any CredentialPort implementation on an underlying storage failure."""


_VALIDATION_SUFFIX = ".validation"
_VALID_MARKER = "valid"
_INVALID_MARKER = "invalid"


class CredentialPort(ABC):
    @abstractmethod
    def get(self, reference: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def store(self, reference: str, secret: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def delete(self, reference: str) -> None:
        raise NotImplementedError

    # Last-known validation outcome per reference (Settings Refinement
    # expansion). Concrete, built on the three abstract operations above —
    # every CredentialPort implementation (macOS Keychain, Windows Credential
    # Manager, the in-memory fake) already stores an arbitrary string per
    # reference, so this state travels through that same storage with no new
    # adapter-specific code and no new persistence subsystem: it is simply
    # stored under a derived, suffixed reference.

    def get_validation(self, reference: str) -> bool | None:
        """The last recorded validation outcome for `reference`, or None if never validated."""
        try:
            marker = self.get(reference + _VALIDATION_SUFFIX)
        except CredentialNotFoundError:
            return None
        return marker == _VALID_MARKER

    def set_validation(self, reference: str, valid: bool) -> None:
        """Records the outcome of validating the secret currently stored at `reference`."""
        self.store(reference + _VALIDATION_SUFFIX, _VALID_MARKER if valid else _INVALID_MARKER)

    def clear_validation(self, reference: str) -> None:
        """Clears any recorded validation outcome for `reference` (e.g. on delete)."""
        try:
            self.delete(reference + _VALIDATION_SUFFIX)
        except CredentialNotFoundError:
            pass
