# Provisions the standalone Python runtime + locked backend dependencies that
# electron-builder bundles as `extraResources` (Increment C: Windows
# equivalent of `build-python-dist.sh`, Increment 6's macOS/Linux script): a
# `uv`-managed CPython distribution, with the project's locked dependency set
# installed directly into it (no PyInstaller or other freezing tool) — plus a
# copy of the backend source (`core`/`adapters`/`api`), so the packaged
# application never requires Python, `uv`, or Node.js development tooling on
# the target machine.
#
# Windows layout: `uv python install` lays out a Windows CPython distribution
# with `python.exe` directly at the distribution root (not under a `bin/`
# subdirectory, as on macOS/Linux) — this script preserves that layout rather
# than reshaping it, since `index.ts`'s packaged-path resolution is written to
# expect it (Increment C).

#Requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# Resolve this script's OWN real path first, mirroring build-python-dist.sh's
# symlink-chain walk: $PSCommandPath is already the invoked file's full path,
# but if it was reached through a symlink/junction, Resolve-Path follows that
# to the real target so SCRIPT_DIR/REPO_ROOT below are anchored to where the
# script actually lives, not to the symlink's own directory.
$ScriptPath = (Resolve-Path -LiteralPath $PSCommandPath).Path
$ScriptDir = Split-Path -Parent $ScriptPath
$RepoRoot = (Resolve-Path -LiteralPath (Join-Path $ScriptDir "..\..")).Path
$ResourcesDir = Join-Path $RepoRoot "desktop\resources"
$PythonDistDir = Join-Path $ResourcesDir "python-dist"
$BackendDir = Join-Path $ResourcesDir "backend"
$PythonVersion = "3.13"

New-Item -ItemType Directory -Force -Path $ResourcesDir | Out-Null

# A leaf-only symlink/junction check (python-dist/backend themselves) is not
# enough: an ANCESTOR component -- desktop\resources itself, or desktop\ --
# being a junction would redirect every path built from it outside the repo
# while each leaf still looks like an ordinary directory. Resolve the actual
# directory we are about to operate in and confirm it is still really inside
# $RepoRoot\desktop\resources before anything destructive runs.
$ResolvedResourcesDir = (Resolve-Path -LiteralPath $ResourcesDir).Path
$ExpectedResourcesDir = Join-Path $RepoRoot "desktop\resources"
if ($ResolvedResourcesDir -ne $ExpectedResourcesDir -and
    -not $ResolvedResourcesDir.StartsWith("$ExpectedResourcesDir\")) {
    Write-Error "error: $ResourcesDir resolves to $ResolvedResourcesDir, outside $ExpectedResourcesDir -- refusing to touch it"
    exit 1
}

Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $PythonDistDir
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $BackendDir

Write-Host "==> Installing standalone CPython $PythonVersion into $PythonDistDir"
uv python install $PythonVersion --install-dir $PythonDistDir
if ($LASTEXITCODE -ne 0) {
    Write-Error "error: uv python install failed with exit code $LASTEXITCODE"
    exit 1
}

# `--install-dir` produces a version-and-platform-qualified directory (e.g.
# cpython-3.13.14-windows-x86_64-none\) plus an unqualified copy/link that
# points at it — not guaranteed relocatable. Resolve to the real
# version-qualified directory and keep only its contents directly under
# python-dist\, so nothing under this directory depends on a path baked in at
# this build step.
$RuntimeDir = Get-ChildItem -Path $PythonDistDir -Directory -Filter "cpython-*" -ErrorAction SilentlyContinue |
    Select-Object -First 1
if ($null -eq $RuntimeDir) {
    Write-Error "error: could not locate the installed CPython runtime directory"
    exit 1
}
$TmpRuntime = Join-Path $ResourcesDir ".python-dist-runtime-tmp"
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $TmpRuntime
Move-Item -Path $RuntimeDir.FullName -Destination $TmpRuntime
Remove-Item -Recurse -Force $PythonDistDir
Move-Item -Path $TmpRuntime -Destination $PythonDistDir

$PythonExe = Join-Path $PythonDistDir "python.exe"
if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    Write-Error "error: expected a python.exe at $PythonExe"
    exit 1
}

Write-Host "==> Installing locked backend dependencies into the standalone runtime"
$RequirementsFile = Join-Path ([System.IO.Path]::GetTempPath()) ([System.IO.Path]::GetRandomFileName())
try {
    Push-Location $RepoRoot
    try {
        uv export --locked --no-dev --no-emit-project --format requirements-txt -o $RequirementsFile
        if ($LASTEXITCODE -ne 0) {
            Write-Error "error: uv export failed with exit code $LASTEXITCODE"
            exit 1
        }
    } finally {
        Pop-Location
    }
    uv pip install --python $PythonExe -r $RequirementsFile --no-deps
    if ($LASTEXITCODE -ne 0) {
        Write-Error "error: uv pip install failed with exit code $LASTEXITCODE"
        exit 1
    }
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $RequirementsFile
}

Write-Host "==> Copying backend source (core/, adapters/, api/)"
New-Item -ItemType Directory -Force -Path $BackendDir | Out-Null
foreach ($pkg in @("core", "adapters", "api")) {
    $dest = Join-Path $BackendDir $pkg
    Copy-Item -Recurse -Path (Join-Path $RepoRoot $pkg) -Destination $dest
    Get-ChildItem -Path $dest -Recurse -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "==> Verifying the bundled runtime imports the bundled backend source"
# $BackendDir reaches the interpreter via its environment, not by string-
# interpolating a PowerShell variable into inline Python source (which would
# break, or worse, inject code, were this path ever to contain a quote or
# backslash-escape sequence Python's own parser would misinterpret).
$env:ATRIA_BACKEND_DIR = $BackendDir
& $PythonExe -c @"
import os
import sys
sys.path.insert(0, os.environ['ATRIA_BACKEND_DIR'])
from adapters.credentials.windows_adapter import WindowsCredentialAdapter
from adapters.persistence.adapter import PersistenceAdapter
from api.composition import Composition
print('build-python-dist.ps1: bundled runtime + backend import OK')
"@
if ($LASTEXITCODE -ne 0) {
    Write-Error "error: bundled runtime failed to import the bundled backend source"
    exit 1
}

Write-Host "==> Done: $PythonDistDir and $BackendDir are ready for electron-builder extraResources"
