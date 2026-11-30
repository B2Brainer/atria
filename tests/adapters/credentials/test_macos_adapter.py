"""macOS Keychain adapter internals — darwin only (the Security framework
bindings this file exercises do not exist on any other platform). Generic
`CredentialPort` contract behavior is covered platform-independently in
`test_adapter.py`.
"""

import sys
from unittest.mock import patch

import pytest

if sys.platform != "darwin":
    pytest.skip(
        "exercises macOS Security-framework-specific adapter internals (darwin only)",
        allow_module_level=True,
    )

from adapters.credentials.macos_adapter import DEFAULT_SERVICE, KeychainAccessError


def test_test_namespace_is_distinct_from_production_default(service):
    assert service != DEFAULT_SERVICE
    assert ".test." in service


def test_forced_keychain_failure_propagates_on_store(adapter):
    with patch.object(adapter, "_sec_item_add", return_value=-34018):
        with pytest.raises(KeychainAccessError):
            adapter.store("forced-fail", "secret")


def test_forced_keychain_failure_propagates_on_get(adapter):
    with patch.object(adapter, "_sec_item_copy_matching", return_value=(-34018, None)):
        with pytest.raises(KeychainAccessError):
            adapter.get("forced-fail")


def test_forced_keychain_failure_propagates_on_delete(adapter):
    with patch.object(adapter, "_sec_item_delete", return_value=-34018):
        with pytest.raises(KeychainAccessError):
            adapter.delete("forced-fail")


def test_store_uses_exact_accessibility_class_and_no_data_protection_flag(adapter, cleanup):
    from Security import (
        kSecAttrAccessible,
        kSecAttrAccessibleWhenUnlockedThisDeviceOnly,
        kSecUseDataProtectionKeychain,
    )

    cleanup.append("ref-accessibility")
    captured_queries: list[dict] = []
    original_add = adapter._sec_item_add

    def spy_add(query):
        captured_queries.append(dict(query))
        return original_add(query)

    with patch.object(adapter, "_sec_item_add", side_effect=spy_add):
        adapter.store("ref-accessibility", "secret")

    assert captured_queries, "expected _sec_item_add to be invoked"
    query = captured_queries[0]
    assert query[kSecAttrAccessible] == kSecAttrAccessibleWhenUnlockedThisDeviceOnly

    # A string/substring check on these PyObjC-bridged constants is a tautology:
    # str(kSecUseDataProtectionKeychain) is its underlying four-char CFString
    # code (e.g. "nleg"), never the Python constant's name. The only genuine
    # check is object identity/equality against the actual constant.
    assert not any(key == kSecUseDataProtectionKeychain for key in query)


def test_no_secret_value_appears_in_adapter_source():
    import pathlib

    repo_root = pathlib.Path(__file__).resolve().parents[3]
    source = (repo_root / "adapters" / "credentials" / "macos_adapter.py").read_text()
    assert "super-secret" not in source
    assert "persisted-secret" not in source
