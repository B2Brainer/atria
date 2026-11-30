// Increment C — static/config checks for Windows packaging. Mirrors the
// precedent in packaging-config.test.ts (Increment 6): asserts on the
// committed configuration files' shape, not on an actual built Windows
// artifact (which requires a real Windows machine — AC 2, 3, 4, 6, 7, 8 are
// verified there instead, per specs/increment-C-windows-packaging.md
// "Verification").
import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

const DESKTOP_ROOT = path.resolve(__dirname, "../..");

// Normalize CRLF to LF: a Windows git checkout (this file's own CI target,
// the `Desktop (Node 24 LTS, Windows)` job) converts committed LF line
// endings to CRLF by default, which would otherwise break every literal
// "\n"-embedded string match below on Windows while passing identically on
// macOS/Linux.
const electronBuilderConfig = readFileSync(
  path.join(DESKTOP_ROOT, "electron-builder.yml"),
  "utf8",
).replace(/\r\n/g, "\n");
const packageJson = JSON.parse(readFileSync(path.join(DESKTOP_ROOT, "package.json"), "utf8"));

describe("electron-builder Windows target (AC 1)", () => {
  it("adds a win: stanza targeting exactly nsis, with nothing after it", () => {
    // A `toContain` check alone would still pass if further keys or target
    // entries followed "- nsis" elsewhere in the file (e.g. a second target
    // or a trailing stanza) -- win: is the last top-level key in this file,
    // so assert the stanza is also the literal end of the file's content.
    expect(electronBuilderConfig.endsWith("win:\n  target:\n    - nsis\n")).toBe(true);
  });

  it("leaves the existing mac: stanza byte-for-byte unchanged", () => {
    // A substring presence check (e.g. matching /hardenedRuntime:\s*true/
    // alone) would still pass if an unrelated mac: key were added, removed,
    // or reordered elsewhere in the stanza -- assert the whole stanza's exact
    // text instead, so any change to it (not just the three keys this
    // increment happens to reference) fails this test.
    expect(electronBuilderConfig).toContain(
      "mac:\n" +
        "  category: public.app-category.productivity\n" +
        "  target:\n" +
        "    - dmg\n" +
        "    - zip\n" +
        "  hardenedRuntime: true\n" +
        "  gatekeeperAssess: false\n" +
        "  entitlements: build/entitlements.mac.plist\n" +
        "  entitlementsInherit: build/entitlements.mac.plist\n" +
        "afterSign: scripts/notarize.cjs\n",
    );
  });
});

describe("Windows packaging npm scripts (AC 2)", () => {
  it("wires build-python-dist.ps1 into a Windows-packaging script", () => {
    expect(packageJson.scripts["package:prepare-python:win"]).toBe(
      "powershell -ExecutionPolicy Bypass -File scripts/build-python-dist.ps1",
    );
  });

  it("wires a package:win script invoking electron-builder --win", () => {
    expect(packageJson.scripts["package:win"]).toBe(
      "npm run build && npm run package:prepare-python:win && electron-builder --win --config electron-builder.yml",
    );
  });

  it("leaves the existing macOS packaging scripts unchanged", () => {
    expect(packageJson.scripts["package:prepare-python"]).toBe("bash scripts/build-python-dist.sh");
    // toBe, not toMatch: a toMatch here would still pass even if the script
    // gained an unrelated flag or lost its npm-run-build prefix, as long as
    // "electron-builder --mac" still appeared somewhere in the string.
    expect(packageJson.scripts["package:mac"]).toBe(
      "npm run build && npm run package:prepare-python && electron-builder --mac --config electron-builder.yml",
    );
  });
});
