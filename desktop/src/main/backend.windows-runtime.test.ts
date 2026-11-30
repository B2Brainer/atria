// Increment B acceptance criteria 1, 2, 6, 7: verification against the REAL
// `python -m api` backend and a userData-equivalent path, on a real
// windows-latest CI runner — not the Node fixture backend.test.ts exercises.
// Reaching readiness here already proves PersistenceAdapter construction
// (api/composition.py's Composition.__init__) succeeded against a real
// Windows path (AC7): a construction failure raises before serve() can write
// the "ready" event, which start() would instead report as a readiness
// rejection. Skipped (not failed) on every other platform/CI job — this
// effort's own windows-latest job is the one that runs it for real.
import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, describe, expect, it } from "vitest";

import { BackendClient } from "./backend";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const isWindows = process.platform === "win32";
const describeOnWindows = isWindows ? describe : describe.skip;

// Resolved once, outside any test, so BackendClient spawns the real Python
// interpreter directly as its `command` — not through the `uv run` wrapper.
// Going through `uv` would put a second process between Node and the
// backend: whether that wrapper forwards stdin EOF and exit status
// transparently on Windows (no POSIX process groups there) is exactly the
// kind of assumption this increment exists to stop making. This is the same
// SHAPE of invocation index.ts's own `ATRIA_PYTHON` override branch already
// uses (an interpreter path invoked directly, no wrapper) — not that
// mechanism itself (this test does not set the env var; it passes the
// resolved path straight through as BackendClient's `command` constructor
// argument).
const pythonExecutable = isWindows
  ? execFileSync("uv", ["run", "python", "-c", "import sys; print(sys.executable)"], {
      cwd: repoRoot,
      encoding: "utf-8",
    }).trim()
  : "";

let client: BackendClient | null = null;

afterEach(async () => {
  if (client) await client.stop();
  client = null;
});

describeOnWindows("BackendClient against the real Python backend (Windows)", () => {
  it(
    "reaches readiness, creates its DB/log files at a userData-equivalent path, and stops gracefully",
    async () => {
      // A packaging-independent stand-in for Electron's
      // app.getPath("userData") on Windows (%APPDATA%\Atria), per Expected
      // Behavior item 5 of specs/increment-B-persistence-runtime-portability-
      // hardening.md: this increment verifies the path-handling/shutdown
      // behavior real packaging would exercise (Increment C's own scope),
      // not packaging itself.
      const userDataDir = mkdtempSync(path.join(tmpdir(), "atria-userdata-"));
      const dbPath = path.join(userDataDir, "atria.sqlite3");
      const logPath = path.join(userDataDir, "logs", "atria-backend.log");

      try {
        client = new BackendClient(
          pythonExecutable,
          ["-m", "api"],
          repoRoot,
          () => {},
          undefined,
          {
            ATRIA_DB_PATH: dbPath,
            ATRIA_LOG_PATH: logPath,
            // Avoids exercising the real Windows Credential Manager adapter
            // here — out of this increment's scope (already verified by
            // Increment A's own CI job).
            ATRIA_CREDENTIALS_BACKEND: "fake",
          },
        );

        await client.start();

        expect(existsSync(dbPath)).toBe(true);
        expect(existsSync(logPath)).toBe(true);

        // Reach past the public API the same way backend.test.ts already
        // does (its "a stdin write failure..." test), to inspect the real
        // child process directly rather than relying on timing alone.
        const spawnedChild = (client as unknown as { process: { pid?: number } }).process;

        const start = Date.now();
        await client.stop();
        const elapsed = Date.now() - start;

        // AC2: this must be the stdin-close graceful path resolving, not
        // the GRACEFUL_SHUTDOWN_TIMEOUT_MS (5s) SIGKILL fallback firing —
        // a force-kill would still make stop() resolve, but would not be
        // evidence that the backend actually got a real shutdown
        // opportunity on Windows, which is this assertion's whole point.
        // The timing bound alone cannot distinguish a clean exit from a
        // crash within the same window, so it is corroborated below with
        // the child's own recorded exit/signal code (stop() does not clear
        // `this.process`, so this is still the exact child that ran).
        expect(elapsed).toBeLessThan(4_000);

        const exitedChild = spawnedChild as unknown as {
          exitCode: number | null;
          signalCode: NodeJS.Signals | null;
        };
        expect(exitedChild.exitCode).toBe(0);
        expect(exitedChild.signalCode).toBeNull();
      } finally {
        // Guarantee the backend process is stopped BEFORE removing its DB/
        // log directory, regardless of which assertion above (if any)
        // threw first: a still-running backend holds file handles into
        // userDataDir on Windows, and removing it out from under a live
        // process would throw (masking the real assertion failure) and
        // leak the temp directory. afterEach's own client.stop() below is
        // then a safe no-op against an already-stopped child.
        if (client) await client.stop();
        rmSync(userDataDir, { recursive: true, force: true });
      }
    },
    20_000,
  );
});
