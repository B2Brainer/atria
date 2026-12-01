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

# CORRECTNESS NOTE (applies to every check in this section): `Resolve-Path`
# on Windows PowerShell does NOT dereference a directory junction/symlink the
# way POSIX `pwd -P` does -- it returns the reparse point's own lexical path
# unchanged, not its target, and `Test-Path` can report a dangling reparse
# point (one whose recorded target no longer exists) as absent even though
# the reparse point itself is a real, present filesystem entry. Every
# existence/identity check below is written around both gaps: detecting the
# `ReparsePoint` attribute directly via `Get-Item -Force`, never by comparing
# `Resolve-Path` outputs or gating on `Test-Path` first.
function Test-IsReparsePoint([string]$LiteralPath) {
    $item = Get-Item -LiteralPath $LiteralPath -Force -ErrorAction SilentlyContinue
    if ($null -eq $item) {
        return $false
    }
    return [bool]($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint)
}

# Follow ONE reparse point to its recorded target, returning the resolved
# path. `$item.Target` is not guaranteed present on every FileSystemInfo
# PowerShell 5.1 returns (StrictMode throws on a genuinely absent property,
# not merely a null one) -- check for the property's existence first rather
# than assume it, and treat its absence as an unresolvable reparse point
# (refuse) rather than letting StrictMode abort the whole script.
function Resolve-OneReparsePoint([string]$LiteralPath) {
    $item = Get-Item -LiteralPath $LiteralPath -Force
    $targetProperty = $item.PSObject.Properties["Target"]
    $target = $null
    if ($null -ne $targetProperty) {
        $target = $targetProperty.Value | Select-Object -First 1
    }
    if ([string]::IsNullOrEmpty($target)) {
        Write-Error -ErrorAction Continue "error: $LiteralPath is a reparse point with no resolvable Target property -- refusing to guess"
        exit 1
    }
    if (-not [System.IO.Path]::IsPathRooted($target)) {
        $target = Join-Path (Split-Path -Parent $LiteralPath) $target
    }
    return $target
}

# Resolve a path to where it actually lives on disk, component by component
# from the root down -- mirroring POSIX `cd -P`/`pwd -P` (which
# build-python-dist.sh relies on), which follows a reparse point/symlink at
# EVERY path component, not just the final (leaf) one. `Resolve-Path` alone
# does not do this at all on Windows; resolving only the leaf component (an
# earlier version of this function) still leaves an ancestor directory
# junction/symlink unresolved and able to redirect every path built under it.
# A loop guard prevents an infinite cycle from a circular reparse chain.
function Resolve-RealDirectory([string]$LiteralPath, [hashtable]$VisitedAcrossCalls) {
    if ($null -eq $VisitedAcrossCalls) {
        $VisitedAcrossCalls = @{}
    }
    $absolute = [System.IO.Path]::GetFullPath((Resolve-Path -LiteralPath $LiteralPath).Path)
    # Keep the root WITH its trailing separator (`C:\`, not `C:`): .NET's own
    # Join-Path/Path.Combine treats "C:" (no trailing separator) as a
    # drive-RELATIVE path (relative to that drive's current directory, a
    # different and non-deterministic location), not "C:\" (the drive's
    # root) -- trimming it here would silently produce an unrooted path every
    # later Join-Path call then builds on.
    $root = [System.IO.Path]::GetPathRoot($absolute)
    $parts = $absolute.Substring($root.Length).Split(
        [System.IO.Path]::DirectorySeparatorChar, [System.IO.Path]::AltDirectorySeparatorChar
    ) | Where-Object { $_ -ne "" }

    $current = $root
    foreach ($part in $parts) {
        $current = Join-Path $current $part
        while (Test-IsReparsePoint $current) {
            # Canonicalize before the cycle check: an uncanonicalized
            # relative target (e.g. "..\..\x") joined textually could
            # describe the same real location under two different-looking
            # strings, evading a check keyed on the raw joined path.
            $current = [System.IO.Path]::GetFullPath($current)
            if ($VisitedAcrossCalls.ContainsKey($current)) {
                Write-Error -ErrorAction Continue "error: symlink/junction loop detected resolving $LiteralPath at $current"
                exit 1
            }
            $VisitedAcrossCalls[$current] = $true
            $target = Resolve-OneReparsePoint $current
            # The target itself may traverse further reparse-point ancestors
            # of its OWN (e.g. a junction whose recorded target sits under a
            # different drive's own junctioned path) -- fully resolve it
            # (component by component, same as this function does) before
            # treating it as this component's real location, rather than
            # substituting it in and only re-checking the combined string as
            # one opaque unit.
            $current = Resolve-RealDirectory $target $VisitedAcrossCalls
        }
    }
    return $current
}

# Recursively remove a directory without ever following a reparse point
# into its target's contents: `Remove-Item -Recurse -Force` on PowerShell
# 5.1 can delete THROUGH a directory reparse point encountered anywhere in
# the tree (not only when the top-level argument is itself one), so every
# reparse-point descendant, at any depth, is removed non-recursively (the
# link itself, never its target) -- walking the real tree by hand instead of
# handing the whole subtree to -Recurse.
function Remove-DirectorySafely([string]$LiteralPath) {
    $item = Get-Item -LiteralPath $LiteralPath -Force -ErrorAction SilentlyContinue
    if ($null -eq $item) {
        # Does not exist, and (per Get-Item -Force returning nothing, not
        # Test-Path, which can misreport a dangling reparse point as absent)
        # is not merely a dangling reparse point either -- nothing to remove.
        return
    }
    if ($item.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
        Remove-Item -LiteralPath $LiteralPath -Force
        return
    }
    if (-not $item.PSIsContainer) {
        # A plain file: removing it once is this call's entire job. Falling
        # through to the container branch below would call Get-ChildItem on
        # a leaf path -- which PowerShell's filesystem provider answers by
        # returning the leaf item itself, not an error -- making the
        # ForEach-Object below delete this same file, and the unconditional
        # Remove-Item after the loop then fail on an already-gone path under
        # $ErrorActionPreference = "Stop".
        Remove-Item -LiteralPath $LiteralPath -Force
        return
    }
    Get-ChildItem -LiteralPath $LiteralPath -Force -ErrorAction SilentlyContinue | ForEach-Object {
        if ($_.PSIsContainer) {
            Remove-DirectorySafely $_.FullName
        } else {
            Remove-Item -LiteralPath $_.FullName -Force
        }
    }
    Remove-Item -LiteralPath $LiteralPath -Force
}

# $PSCommandPath is already the invoked file's full path, but if it (or any
# directory above it) was reached through a symlink/junction, this resolves
# to where the script actually lives, so $RepoRoot is anchored there -- not
# to the symlink/junction's own location.
$ScriptPath = Resolve-RealDirectory $PSCommandPath
$ScriptDir = Split-Path -Parent $ScriptPath
$RepoRoot = Resolve-RealDirectory (Join-Path $ScriptDir "..\..")
$ResourcesDir = Join-Path $RepoRoot "desktop\resources"
$PythonDistDir = Join-Path $ResourcesDir "python-dist"
$BackendDir = Join-Path $ResourcesDir "backend"
$PythonVersion = "3.13"

# A leaf-only check (python-dist/backend themselves, re-asserted immediately
# before each destructive operation below) is not enough on its own: an
# ANCESTOR component -- desktop\resources itself, or desktop\ -- being a
# reparse point would redirect every path built from it outside the repo
# while each leaf still looks like an ordinary directory. Check every
# existing ancestor from the repo root down to (and including)
# $ResourcesDir, BEFORE anything -- including directory creation -- touches
# the filesystem. (`$RepoRoot`/`$ScriptDir` are themselves already fully
# resolved real paths via Resolve-RealDirectory above, so this is on top of,
# not instead of, that full-chain resolution.)
$AncestorsToCheck = @(
    (Join-Path $RepoRoot "desktop"),
    $ResourcesDir
)
foreach ($ancestor in $AncestorsToCheck) {
    if (Test-IsReparsePoint $ancestor) {
        Write-Error -ErrorAction Continue "error: $ancestor is a symlink/junction -- refusing to touch it (would redirect this script's output outside the repository)"
        exit 1
    }
}

New-Item -ItemType Directory -Force -Path $ResourcesDir | Out-Null
# Re-check immediately after creation: Force-creating a directory is a no-op
# if $ResourcesDir already existed as an ordinary directory, but confirms the
# path New-Item just touched is still the plain directory this check expects,
# not a reparse point created between the check above and this line.
if (Test-IsReparsePoint $ResourcesDir) {
    Write-Error -ErrorAction Continue "error: $ResourcesDir is a symlink/junction -- refusing to touch it (would redirect this script's output outside the repository)"
    exit 1
}

# Leaf check: a reparse point here would itself be an escape surface
# independent of the ancestor checks above (python-dist/backend being
# reparse points, not just something under them). Remove-DirectorySafely
# below is already fully reparse-point-safe at every depth, but this check
# still refuses outright rather than silently unlinking something the
# caller did not expect to be a link.
foreach ($leaf in @($PythonDistDir, $BackendDir)) {
    if (Test-IsReparsePoint $leaf) {
        Write-Error -ErrorAction Continue "error: $leaf is a symlink/junction -- refusing to recursively delete through it"
        exit 1
    }
}
Remove-DirectorySafely $PythonDistDir
Remove-DirectorySafely $BackendDir

Write-Host "==> Installing standalone CPython $PythonVersion into $PythonDistDir"
uv python install $PythonVersion --install-dir $PythonDistDir
if ($LASTEXITCODE -ne 0) {
    Write-Error -ErrorAction Continue "error: uv python install failed with exit code $LASTEXITCODE"
    exit 1
}

# `--install-dir` produces a version-and-platform-qualified directory (e.g.
# cpython-3.13.14-windows-x86_64-none\) plus an unqualified copy/link that
# points at it — not guaranteed relocatable. Resolve to the real
# version-qualified directory and keep only its contents directly under
# python-dist\, so nothing under this directory depends on a path baked in at
# this build step.
#
# Explicitly exclude reparse points (the unqualified link itself) from the
# candidates: `-Filter "cpython-*"` matches both the real versioned directory
# and that unqualified link if it is also directory-shaped, and nothing
# guarantees Get-ChildItem returns the real directory first -- picking the
# link here would mean the Remove-Item -Recurse -Force below operates through
# a reparse point instead of the real, self-contained directory this script
# must own and relocate.
$RuntimeDir = Get-ChildItem -Path $PythonDistDir -Directory -Filter "cpython-*" -ErrorAction SilentlyContinue |
    Where-Object { -not ($_.Attributes -band [System.IO.FileAttributes]::ReparsePoint) } |
    Select-Object -First 1
if ($null -eq $RuntimeDir) {
    Write-Error -ErrorAction Continue "error: could not locate the installed CPython runtime directory"
    exit 1
}
$TmpRuntime = Join-Path $ResourcesDir ".python-dist-runtime-tmp"
# $TmpRuntime is a path this script names, not yet created at this point in
# a normal run -- but a prior interrupted run, or an adversarial pre-existing
# file at that exact name, could have left a reparse point there, which
# Remove-DirectorySafely/Move-Item must not blindly follow or overwrite
# through.
if (Test-IsReparsePoint $TmpRuntime) {
    Write-Error -ErrorAction Continue "error: $TmpRuntime is a symlink/junction -- refusing to touch it"
    exit 1
}
Remove-DirectorySafely $TmpRuntime
Move-Item -Path $RuntimeDir.FullName -Destination $TmpRuntime

# The real runtime directory is already moved out above; what remains under
# $PythonDistDir is, at most, uv's own unqualified copy/link plus incidental
# install metadata. Remove-DirectorySafely (not `Remove-Item -Recurse
# -Force`) never follows a reparse point encountered at any depth into its
# target's contents.
Remove-DirectorySafely $PythonDistDir
Move-Item -Path $TmpRuntime -Destination $PythonDistDir

$PythonExe = Join-Path $PythonDistDir "python.exe"
if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
    Write-Error -ErrorAction Continue "error: expected a python.exe at $PythonExe"
    exit 1
}

Write-Host "==> Installing locked backend dependencies into the standalone runtime"
$RequirementsFile = Join-Path ([System.IO.Path]::GetTempPath()) ([System.IO.Path]::GetRandomFileName())
try {
    Push-Location $RepoRoot
    try {
        uv export --locked --no-dev --no-emit-project --format requirements-txt -o $RequirementsFile
        if ($LASTEXITCODE -ne 0) {
            Write-Error -ErrorAction Continue "error: uv export failed with exit code $LASTEXITCODE"
            exit 1
        }
    } finally {
        Pop-Location
    }
    # --break-system-packages: uv marks a standalone-installed interpreter as
    # "externally managed" (PEP 668) on Windows the same as it does on
    # macOS/Linux -- build-python-dist.sh already passes this flag for
    # exactly that reason; omitting it here was this script's own gap,
    # surfaced by a real windows-latest CI run failing with "externally
    # managed" during uv pip install.
    uv pip install --python $PythonExe -r $RequirementsFile --no-deps --break-system-packages
    if ($LASTEXITCODE -ne 0) {
        Write-Error -ErrorAction Continue "error: uv pip install failed with exit code $LASTEXITCODE"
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
    Write-Error -ErrorAction Continue "error: bundled runtime failed to import the bundled backend source"
    exit 1
}

Write-Host "==> Done: $PythonDistDir and $BackendDir are ready for electron-builder extraResources"
