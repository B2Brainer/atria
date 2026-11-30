// Regression guard: a sandboxed Electron renderer (the default since Electron
// 20, and this app's default — no `sandbox: false` is set) can only execute a
// CommonJS preload script. An ESM preload (what this package's "type":
// "module" would otherwise produce, and what electron-vite emitted before
// `electron.vite.config.ts` was corrected) fails to execute under sandbox
// with NO visible error in the main process — contextBridge.exposeInMainWorld
// silently never runs, window.atria stays undefined, and every renderer call
// fails with "Cannot read properties of undefined (reading '<method>')".
// This was caught only by an actual GUI click-through, not by any unit test,
// so it is pinned here against the real build output.
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";

import { beforeAll, describe, expect, it } from "vitest";

const desktopRoot = path.resolve(__dirname, "../..");
const preloadOutputPath = path.join(desktopRoot, "out/preload/index.js");
// The already-installed local binary, not `npx electron-vite`: npx resolves
// and may fetch from the registry if its local-first lookup ever misses,
// which a test has no business doing (network access, version drift).
const electronViteBin = path.join(desktopRoot, "node_modules/.bin/electron-vite");

beforeAll(() => {
  // Increment B: npm installs a local bin as a `.cmd` shim on Windows, which
  // Node cannot execute directly via execFileSync without `shell: true` (a
  // `.cmd`/`.bat` file is a batch script, not a native executable — Node's
  // own docs call this out for spawn/execFile). This is the first time this
  // test has ever run on Windows (the desktop test suite had no Windows CI
  // job before this increment added one), so the gap was never exposed
  // until now. `electronViteBin`/"build" are both fixed, non-user-supplied
  // values, so `shell: true` here carries no injection risk.
  execFileSync(electronViteBin, ["build"], {
    cwd: desktopRoot,
    stdio: "pipe",
    shell: process.platform === "win32",
  });
}, 60_000);

describe("preload build output", () => {
  it("is built as CommonJS, not ESM", () => {
    const source = readFileSync(preloadOutputPath, "utf-8");

    expect(source).toContain("require(");
    expect(source).not.toMatch(/^\s*import\s/m);
    expect(source).not.toMatch(/^\s*export\s/m);
  });
});
