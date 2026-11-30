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

const electronBuilderConfig = readFileSync(
  path.join(DESKTOP_ROOT, "electron-builder.yml"),
  "utf8",
);
const packageJson = JSON.parse(readFileSync(path.join(DESKTOP_ROOT, "package.json"), "utf8"));

describe("electron-builder Windows target (AC 1)", () => {
  it("adds a win: stanza targeting nsis", () => {
    expect(electronBuilderConfig).toMatch(/\nwin:\s*\n\s*target:\s*\n\s*-\s*nsis/);
  });

  it("leaves the existing mac: stanza and its signing/notarization configuration unchanged", () => {
    expect(electronBuilderConfig).toMatch(/hardenedRuntime:\s*true/);
    expect(electronBuilderConfig).toMatch(/entitlements:\s*build\/entitlements\.mac\.plist/);
    expect(electronBuilderConfig).toMatch(/afterSign:\s*scripts\/notarize\.cjs/);
  });
});

describe("Windows packaging npm scripts (AC 2)", () => {
  it("wires build-python-dist.ps1 into a Windows-packaging script", () => {
    expect(packageJson.scripts["package:prepare-python:win"]).toMatch(
      /build-python-dist\.ps1/,
    );
  });

  it("wires a package:win script invoking electron-builder --win", () => {
    expect(packageJson.scripts["package:win"]).toMatch(/package:prepare-python:win/);
    expect(packageJson.scripts["package:win"]).toMatch(/electron-builder --win/);
  });

  it("leaves the existing macOS packaging scripts unchanged", () => {
    expect(packageJson.scripts["package:prepare-python"]).toBe("bash scripts/build-python-dist.sh");
    expect(packageJson.scripts["package:mac"]).toMatch(/electron-builder --mac/);
  });
});
