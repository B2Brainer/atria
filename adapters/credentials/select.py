"""Platform selection for the real (OS-native) CredentialPort implementation.

Shared by `api/composition.py` (production wiring) and any test that needs
the real adapter for the running platform rather than the in-memory fake.
"""

from __future__ import annotations

import sys

from core.ports.credentials import CredentialPort


class UnsupportedPlatformError(RuntimeError):
    """Raised when no real CredentialPort implementation exists for this platform.

    Deliberately NOT a subclass of CredentialAccessError: callers that catch
    this specific type to fall back to a test double (e.g. on Linux CI) must
    never also silently swallow a genuine adapter storage failure, which is
    a CredentialAccessError (itself a RuntimeError subclass) — a bare
    `except RuntimeError` would catch both indiscriminately.
    """


def real_credential_adapter(namespace: str) -> CredentialPort:
    if sys.platform == "darwin":
        from adapters.credentials.macos_adapter import MacOSCredentialAdapter

        return MacOSCredentialAdapter(service=namespace)
    if sys.platform == "win32":
        from adapters.credentials.windows_adapter import WindowsCredentialAdapter

        return WindowsCredentialAdapter(namespace=namespace)
    raise UnsupportedPlatformError(
        f"No real CredentialPort implementation for platform {sys.platform!r}"
    )
