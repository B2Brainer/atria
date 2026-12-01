import path from "node:path";

import { describe, expect, it } from "vitest";

import { resolvePackagedPythonExecutable } from "./packaged-paths";

describe("resolvePackagedPythonExecutable (Increment C, AC 5)", () => {
  it("resolves to python.exe at the distribution root on win32", () => {
    expect(resolvePackagedPythonExecutable("win32", "/resources")).toBe(
      path.join("/resources", "python-dist", "python.exe"),
    );
  });

  it("resolves to bin/python3 on darwin, unchanged from before this increment", () => {
    expect(resolvePackagedPythonExecutable("darwin", "/resources")).toBe(
      path.join("/resources", "python-dist", "bin", "python3"),
    );
  });

  it("resolves to bin/python3 on linux", () => {
    expect(resolvePackagedPythonExecutable("linux", "/resources")).toBe(
      path.join("/resources", "python-dist", "bin", "python3"),
    );
  });
});
