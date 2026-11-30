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
// The already-installed local package's own JS entry point, invoked via the
// current `node` binary (`process.execPath`) — not the `node_modules/.bin`
// shim and not `npx electron-vite`. Increment B: on Windows, the `.bin` shim
// is a `.cmd` batch script, not a native executable; running it requires
// `shell: true`, which in turn requires the invoked path itself to be quoted
// (Node does not quote it automatically), silently breaking on any checkout
// path containing a space. Spawning node directly on electron-vite's own
// `.js` entry sidesteps both problems at once, identically on every
// platform, no shell involved. `npx` is avoided for its own reason: it
// resolves and may fetch from the registry if its local-first lookup ever
// misses, which a test has no business doing (network access, version
// drift). This is the first time this test (or the desktop suite at all)
// had ever run on Windows — the desktop test suite had no Windows CI job
// before this increment added one — so neither gap was exposed until now.
const electronViteEntry = path.join(desktopRoot, "node_modules/electron-vite/bin/electron-vite.js");

beforeAll(() => {
  execFileSync(process.execPath, [electronViteEntry, "build"], {
    cwd: desktopRoot,
    stdio: "pipe",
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
