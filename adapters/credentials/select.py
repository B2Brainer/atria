"""Platform selection for the real (OS-native) CredentialPort implementation.

Shared by `api/composition.py` (production wiring) and any test that needs
the real adapter for the running platform rather than the in-memory fake.
"""

from __future__ import annotations

import sys

from core.ports.credentials import CredentialPort


def real_credential_adapter(namespace: str) -> CredentialPort:
    if sys.platform == "darwin":
        from adapters.credentials.adapter import CredentialAdapter

        return CredentialAdapter(service=namespace)
    if sys.platform == "win32":
        from adapters.credentials.windows_adapter import WindowsCredentialAdapter

        return WindowsCredentialAdapter(namespace=namespace)
    raise RuntimeError(f"No real CredentialPort implementation for platform {sys.platform!r}")
