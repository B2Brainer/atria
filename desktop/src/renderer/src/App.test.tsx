// Independent verification (test-engineer) — AI Model Selection increment,
// AC3: App.tsx fetches the catalog once via atria.listModels() and the
// result reaches ChatWorkspace's `models` prop. No test previously covered
// this path (preload/index.test.ts only asserts listModels is part of the
// bridge operation set; it does not exercise App.tsx's own wiring).
import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { atria } from "./api";

vi.mock("./api", () => ({
  atria: {
    listCycles: vi.fn(),
    listModels: vi.fn(),
    listByCycle: vi.fn(),
  },
}));

afterEach(() => {
  vi.clearAllMocks();
});

const FAKE_MODELS = [
  { provider_id: "openai", model_id: "gpt-4o-mini", display_name: "GPT-4o mini", context_window: null },
  { provider_id: "openai", model_id: "gpt-4o", display_name: "GPT-4o", context_window: null },
];

describe("App", () => {
  it("fetches the model catalog exactly once and passes it to ChatWorkspace", async () => {
    vi.mocked(atria.listCycles).mockResolvedValue([]);
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockResolvedValue([]);

    render(<App />);

    // ChatWorkspace's selector trigger renders the first catalog entry's
    // label once App has fetched and forwarded the catalog as props.
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /GPT-4o mini/ })).toBeInTheDocument();
    });

    expect(atria.listModels).toHaveBeenCalledTimes(1);
  });
});
