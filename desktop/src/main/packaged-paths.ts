import path from "node:path";

// Isolated from index.ts (which has electron-import side effects at module
// top level, e.g. app.setName()) so this platform branch can be unit tested
// without mocking electron itself (Increment C, AC 5).
export function resolvePackagedPythonExecutable(
  platform: NodeJS.Platform,
  resourcesPath: string,
): string {
  // `build-python-dist.ps1`'s Windows distribution lays out `python.exe`
  // directly at its root, matching `uv python install`'s own Windows layout
  // -- unlike macOS/Linux's `bin/python3`, produced by `build-python-dist.sh`.
  return platform === "win32"
    ? path.join(resourcesPath, "python-dist", "python.exe")
    : path.join(resourcesPath, "python-dist", "bin", "python3");
}
