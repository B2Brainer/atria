"""Acceptance criterion 9: core/ never imports adapters/, api/, httpx, or sqlalchemy.

Provider Integration Component, Increment C AC8 extends this same mechanical
check to `adapters/providers/`: that component's own AGENTS.md-documented
boundary ("may depend on core/, never the reverse", and never on `api/` or
`desktop/`) was, before this increment, enforced only in prose. This converts
Increment A's one-time manual "import-graph inspection"
(`Brainer/development/specs/provider-integration-a.md` AC9) into the same
automated, repeatable ast-based scan already established here for `core/`,
rather than introducing a second mechanism (e.g. `import-linter`).
"""

import ast
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
CORE_ROOT = REPO_ROOT / "core"
PROVIDERS_ROOT = REPO_ROOT / "adapters" / "providers"
FORBIDDEN_MODULES = ("adapters", "api", "httpx", "sqlalchemy")
PROVIDERS_FORBIDDEN_MODULES = ("api", "desktop")


def _imported_top_level_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def _python_files(root: Path) -> list[Path]:
    return sorted(root.rglob("*.py"))


def _core_python_files() -> list[Path]:
    return _python_files(CORE_ROOT)


def test_core_has_python_files_to_check():
    assert _core_python_files(), "expected core/ to contain Python modules"


def test_core_never_imports_forbidden_modules():
    violations = []
    for path in _core_python_files():
        modules = _imported_top_level_modules(path.read_text())
        hit = modules & set(FORBIDDEN_MODULES)
        if hit:
            violations.append((path, hit))

    assert not violations, f"forbidden imports found in core/: {violations}"


def _providers_python_files() -> list[Path]:
    return _python_files(PROVIDERS_ROOT)


def test_providers_has_python_files_to_check():
    assert _providers_python_files(), "expected adapters/providers/ to contain Python modules"


def test_providers_never_imports_api_or_desktop():
    violations = []
    for path in _providers_python_files():
        modules = _imported_top_level_modules(path.read_text())
        hit = modules & set(PROVIDERS_FORBIDDEN_MODULES)
        if hit:
            violations.append((path, hit))

    assert not violations, f"forbidden imports found in adapters/providers/: {violations}"
