// Increment B acceptance criteria 1, 2, 6, 7: verification against the REAL
// `python -m api` backend and a userData-equivalent path, on a real
// windows-latest CI runner — not the Node fixture backend.test.ts exercises.
// Reaching readiness here already proves PersistenceAdapter construction
// (api/composition.py's Composition.__init__) succeeded against a real
// Windows path (AC7): a construction failure raises before serve() can write
// the "ready" event, which start() would instead report as a readiness
// rejection. Skipped (not failed) on every other platform/CI job — this
// effort's own windows-latest job is the one that runs it for real.
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { afterEach, describe, expect, it } from "vitest";

import { BackendClient } from "./backend";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const isWindows = process.platform === "win32";
const describeOnWindows = isWindows ? describe : describe.skip;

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
      // app.getPath("userData") on Windows (%APPDATA%\Atria): this
      // increment verifies the path-handling/shutdown behavior real
      // packaging would exercise (Increment C's own scope), not packaging
      // itself.
      const userDataDir = mkdtempSync(path.join(tmpdir(), "atria-userdata-"));
      const dbPath = path.join(userDataDir, "atria.sqlite3");
      const logPath = path.join(userDataDir, "logs", "atria-backend.log");

      try {
        client = new BackendClient(
          "uv",
          ["run", "python", "-m", "api"],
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

        const start = Date.now();
        await client.stop();
        const elapsed = Date.now() - start;

        // AC2: this must be the stdin-close graceful path resolving, not
        // the GRACEFUL_SHUTDOWN_TIMEOUT_MS (5s) SIGKILL fallback firing —
        // a force-kill would still make stop() resolve, but would not be
        // evidence that the backend actually got a real shutdown
        // opportunity on Windows, which is this assertion's whole point.
        expect(elapsed).toBeLessThan(4_000);
      } finally {
        rmSync(userDataDir, { recursive: true, force: true });
      }
    },
    20_000,
  );
});
