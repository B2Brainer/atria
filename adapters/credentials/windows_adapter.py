"""WindowsCredentialAdapter — implements CredentialPort against Windows Credential Manager.

Uses ``pywin32``'s ``win32cred`` module, a thin, in-process wrapper over the
Win32 ``Advapi32`` ``Cred*`` API (``CredWrite``/``CredRead``/``CredDelete``) —
never shells out to a subprocess, mirroring the macOS ``MacOSCredentialAdapter``'s
choice of direct, in-process framework bindings over a cross-platform
abstraction such as ``keyring``.

Public contract (per the Interfaces specification): ``get()``, ``store()``,
``delete()``. ``_read_credential()``, ``_write_credential()``, and
``_remove_credential()`` are internal, invoked only from those public
operations. ``_cred_write``, ``_cred_read``, ``_cred_delete`` are thin
wrappers around the ``win32cred`` calls, kept separate so tests can spy on
the exact arguments passed to Credential Manager, mirroring the macOS
adapter's ``_sec_item_*`` split.

``reference`` -> Credential Manager identity mapping: Windows Credential
Manager has a single ``TargetName`` identity (no separate service/account
attributes as in the macOS Keychain), so ``namespace`` and ``reference`` are
joined into one target name: ``f"{namespace}/{reference}"``. ``namespace`` is
fixed per adapter instance, defaulting to ``DEFAULT_NAMESPACE`` for
production use. Tests must construct a ``WindowsCredentialAdapter`` with a
distinct, test-scoped ``namespace`` so test runs never read, write, or
delete a production credential entry.

A generic credential (``CRED_TYPE_GENERIC``) is used, matching the Keychain
adapter's generic-password class; ``CredWrite`` always overwrites an existing
credential for the same target name, so there is no duplicate-item failure
mode to special-case (unlike the Keychain's ``SecItemAdd``/``SecItemUpdate``
split).
"""

from __future__ import annotations

import pywintypes
import win32cred
from core.ports.credentials import CredentialAccessError, CredentialNotFoundError, CredentialPort

DEFAULT_NAMESPACE = "com.atria.credentials"

# Windows error code for "the referenced handle/item was not found", returned
# by CredRead/CredDelete when no credential exists for the given target name.
_ERROR_NOT_FOUND = 1168


class WindowsCredentialAdapter(CredentialPort):
    def __init__(self, namespace: str = DEFAULT_NAMESPACE) -> None:
        self._namespace = namespace

    def _target_name(self, reference: str) -> str:
        return f"{self._namespace}/{reference}"

    def _cred_write(self, target_name: str, secret: str) -> None:
        win32cred.CredWrite(
            {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": target_name,
                "CredentialBlob": secret,
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
            },
            0,
        )

    def _cred_read(self, target_name: str) -> dict:
        return win32cred.CredRead(target_name, win32cred.CRED_TYPE_GENERIC)

    def _cred_delete(self, target_name: str) -> None:
        win32cred.CredDelete(target_name, win32cred.CRED_TYPE_GENERIC)

    def _write_credential(self, reference: str, secret: str) -> None:
        target_name = self._target_name(reference)
        try:
            self._cred_write(target_name, secret)
        except pywintypes.error as exc:
            raise CredentialAccessError(
                f"Credential Manager write failed for reference {reference!r} ({exc})"
            ) from exc

    def _read_credential(self, reference: str) -> str:
        target_name = self._target_name(reference)
        try:
            credential = self._cred_read(target_name)
        except pywintypes.error as exc:
            if exc.winerror == _ERROR_NOT_FOUND:
                raise CredentialNotFoundError(
                    f"No Credential Manager entry for reference {reference!r}"
                ) from exc
            raise CredentialAccessError(
                f"Credential Manager read failed for reference {reference!r} ({exc})"
            ) from exc

        # pywin32 encodes a `str` CredentialBlob as UTF-16LE on write and
        # returns it as `bytes` on read for a generic credential — the
        # isinstance guard only exists because that encode/decode convention
        # is pywin32's own, undocumented-in-signature behavior, not a Win32
        # API guarantee this adapter controls.
        blob = credential["CredentialBlob"]
        if not isinstance(blob, bytes):
            return blob
        try:
            return blob.decode("utf-16-le")
        except UnicodeDecodeError as exc:
            # A credential this adapter did not itself write (or external
            # Credential Manager corruption) must surface as the same
            # storage-failure contract as any other read failure, not an
            # unrelated, undocumented UnicodeDecodeError escaping the port.
            raise CredentialAccessError(
                f"Credential Manager entry for reference {reference!r} is not a valid "
                "UTF-16LE-encoded secret"
            ) from exc

    def _remove_credential(self, reference: str) -> None:
        target_name = self._target_name(reference)
        try:
            self._cred_delete(target_name)
        except pywintypes.error as exc:
            if exc.winerror == _ERROR_NOT_FOUND:
                raise CredentialNotFoundError(
                    f"No Credential Manager entry for reference {reference!r}"
                ) from exc
            raise CredentialAccessError(
                f"Credential Manager delete failed for reference {reference!r} ({exc})"
            ) from exc

    def get(self, reference: str) -> str:
        return self._read_credential(reference)

    def store(self, reference: str, secret: str) -> None:
        self._write_credential(reference, secret)

    def delete(self, reference: str) -> None:
        self._remove_credential(reference)
