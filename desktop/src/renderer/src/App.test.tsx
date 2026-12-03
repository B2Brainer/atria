// Independent verification (test-engineer) — AI Model Selection increment,
// AC3: App.tsx fetches the catalog once via atria.listModels() and the
// result reaches ChatWorkspace's `models` prop. No test previously covered
// this path (preload/index.test.ts only asserts listModels is part of the
// bridge operation set; it does not exercise App.tsx's own wiring).
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import App from "./App";
import { atria } from "./api";
import type { InteractionRecord } from "../../shared/types";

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

// The first entry deliberately differs from "gpt-4o-mini" (the formerly
// hardcoded default): a sentinel coinciding with that prior default would
// pass even if App.tsx ignored the fetched catalog and ChatWorkspace fell
// back to its own old literal, so this proves the catalog is what's shown.
const FAKE_MODELS = [
  { provider_id: "anthropic", model_id: "claude-sonnet", display_name: "Claude Sonnet", context_window: null },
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
      expect(screen.getByRole("button", { name: /Claude Sonnet/ })).toBeInTheDocument();
    });

    expect(atria.listModels).toHaveBeenCalledTimes(1);
  });

  // Increment 14 AC9/Open Decisions 4: App.tsx is the actual caller that
  // derives `interactionType` from `detailsRecord.sequence` and passes it to
  // InteractionDetailsPanel — this test exercises that derivation itself
  // (not just the panel rendering a prop it was handed directly, which
  // InteractionDetailsPanel.test.tsx already covers).
  it("derives interactionType from the viewed record's own sequence, for both a cycle's first and a later interaction", async () => {
    const firstRecord: InteractionRecord = {
      id: "rec-first",
      cycle_id: "cycle-1",
      sequence: 1,
      request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "hello", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    const laterRecord: InteractionRecord = {
      ...firstRecord,
      id: "rec-later",
      sequence: 2,
      request: { ...firstRecord.request, input: "and then?" },
    };

    vi.mocked(atria.listCycles).mockResolvedValue([]);
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockResolvedValue([firstRecord, laterRecord]);

    render(<App />);
    await waitFor(() => {
      expect(screen.getAllByText("Interaction details").length).toBeGreaterThan(0);
    });

    const panelTypeValue = () =>
      Array.from(document.querySelectorAll(".details-panel .detail-row")).find(
        (row) => row.querySelector(".detail-row-label")?.textContent === "Type",
      )?.querySelector(".detail-row-value")?.textContent;

    fireEvent.click(screen.getAllByText("Interaction details")[0]);
    await waitFor(() => expect(panelTypeValue()).toBe("Clean interaction"));
    fireEvent.click(screen.getByLabelText("Close"));

    fireEvent.click(screen.getAllByText("Interaction details")[1]);
    await waitFor(() => expect(panelTypeValue()).toBe("Unclean interaction"));
  });
});
