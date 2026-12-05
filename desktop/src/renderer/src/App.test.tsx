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
    getCycleSummary: vi.fn(),
    deleteCycle: vi.fn(),
    getCredentialStatus: vi.fn(),
    setCredential: vi.fn(),
    removeCredential: vi.fn(),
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

  // Increment 15 AC8: opening one details panel always closes the other —
  // at most one of InteractionDetailsPanel/CycleDetailsPanel is ever rendered.
  it("closes InteractionDetailsPanel when CycleDetailsPanel is opened, and vice versa", async () => {
    const record = {
      id: "rec-1",
      cycle_id: "cycle-1",
      sequence: 1,
      request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "hello", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    vi.mocked(atria.listCycles).mockResolvedValue([]);
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockResolvedValue([record]);
    vi.mocked(atria.getCycleSummary).mockResolvedValue({
      cycle_id: "cycle-1",
      models_used: ["gpt-4o-mini"],
      status: "completed",
      started_at: new Date().toISOString(),
      last_activity_at: new Date().toISOString(),
      total_duration: 1,
      total_input_tokens: 1,
      total_output_tokens: 1,
      total_cost: "0.01",
      interaction_count: 1,
      interactions_with_unknown_cost: 0,
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("Interaction details")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Interaction details"));
    await waitFor(() => expect(screen.getByLabelText("Close")).toBeInTheDocument());
    expect(document.querySelector(".details-panel h2")?.textContent).toBe("Interaction details");

    fireEvent.click(screen.getByRole("button", { name: "Cycle details" }));
    await waitFor(() =>
      expect(document.querySelectorAll(".details-panel")).toHaveLength(1),
    );
    expect(document.querySelector(".details-panel h2")?.textContent).toBe("Cycle details");
  });

  // Increment 15 AC10, Expected Behavior item 10: deleting a cycle from the
  // open CycleDetailsPanel must close the panel AND cause the deleted cycle
  // to disappear from the sidebar history list, via App.tsx's own
  // handleCycleDeleted -> refreshCycles wiring — not just the panel's own
  // onDeleted callback being invoked (CycleDetailsPanel.test.tsx already
  // covers that in isolation; this exercises the real App-level effect).
  it("removes the deleted cycle from the sidebar and closes the panel end-to-end", async () => {
    const record = {
      id: "rec-1",
      cycle_id: "cycle-1",
      sequence: 1,
      request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "hello", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockImplementation(async (cycleId: string) =>
      cycleId === "cycle-1" ? [record] : [],
    );
    vi.mocked(atria.getCycleSummary).mockResolvedValue({
      cycle_id: "cycle-1",
      models_used: ["gpt-4o-mini"],
      status: "completed",
      started_at: new Date().toISOString(),
      last_activity_at: new Date().toISOString(),
      total_duration: 1,
      total_input_tokens: 1,
      total_output_tokens: 1,
      total_cost: "0.01",
      interaction_count: 1,
      interactions_with_unknown_cost: 0,
    });
    vi.mocked(atria.listCycles).mockResolvedValue(["cycle-1"]);
    vi.mocked(atria.deleteCycle).mockResolvedValue({ success: true });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);

    render(<App />);
    // Select "cycle-1" from the sidebar so it becomes the active cycle (its
    // title is derived from the first record's truncated input, same as
    // ChatWorkspace's own history-building convention).
    await waitFor(() => expect(screen.getByText("hi")).toBeInTheDocument());
    fireEvent.click(screen.getByText("hi"));
    await waitFor(() => expect(screen.getAllByText("hi").length).toBeGreaterThan(0));
    vi.mocked(atria.listCycles).mockResolvedValue([]);

    fireEvent.click(screen.getByRole("button", { name: "Cycle details" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Delete cycle" })).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Delete cycle" }));

    await waitFor(() => expect(atria.deleteCycle).toHaveBeenCalledWith("cycle-1"));
    await waitFor(() => expect(atria.listCycles).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(document.querySelector(".details-panel")).not.toBeInTheDocument());
    expect(screen.queryByText("hi")).not.toBeInTheDocument();

    confirmSpy.mockRestore();
  });

  // Regression (review finding, Increment 15): "View details" from a
  // CycleDetailsPanel whose cycle is no longer the active cycle must still
  // open InteractionDetailsPanel with that exact record — not silently
  // render nothing because the record isn't in App.tsx's active-cycle
  // `records` state. Fixed by passing the full record through onViewDetails
  // instead of looking it up by id afterward.
  it("opens Interaction Details for a record from a CycleDetailsPanel whose cycle is no longer active", async () => {
    const recordA = {
      id: "rec-a",
      cycle_id: "cycle-a",
      sequence: 1,
      request: { input: "message a", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "reply a", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    const recordB = {
      id: "rec-b",
      cycle_id: "cycle-b",
      sequence: 1,
      request: { input: "message b", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "reply b", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listCycles).mockResolvedValue(["cycle-a", "cycle-b"]);
    vi.mocked(atria.listByCycle).mockImplementation(async (cycleId: string) =>
      cycleId === "cycle-a" ? [recordA] : cycleId === "cycle-b" ? [recordB] : [],
    );
    vi.mocked(atria.getCycleSummary).mockResolvedValue({
      cycle_id: "cycle-a",
      models_used: ["gpt-4o-mini"],
      status: "completed",
      started_at: new Date().toISOString(),
      last_activity_at: new Date().toISOString(),
      total_duration: 1,
      total_input_tokens: 1,
      total_output_tokens: 1,
      total_cost: "0.01",
      interaction_count: 1,
      interactions_with_unknown_cost: 0,
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("message a")).toBeInTheDocument());
    fireEvent.click(screen.getByText("message a"));
    await waitFor(() => expect(screen.getAllByText("message a").length).toBeGreaterThan(0));

    fireEvent.click(screen.getByRole("button", { name: "Cycle details" }));
    await waitFor(() => expect(screen.getByText("#1")).toBeInTheDocument());

    // Switch the active cycle away from cycle-a while its CycleDetailsPanel
    // remains open (Expected Behavior item 8: the panel keeps showing its
    // own already-fetched cycle-a data).
    fireEvent.click(screen.getByText("message b"));
    await waitFor(() => expect(screen.getAllByText("message b").length).toBeGreaterThan(0));

    fireEvent.click(screen.getByText("View details"));

    await waitFor(() =>
      expect(document.querySelector(".details-panel h2")?.textContent).toBe("Interaction details"),
    );
    expect(screen.getByText("reply a")).toBeInTheDocument();
  });

  // Settings Refinement expansion, Expected Behavior 8 / AC14-16: entering
  // Settings must close any open details panel, and returning to the
  // workspace must preserve the previously selected cycle/conversation.
  it("closes an open Interaction Details panel when Settings is opened, and preserves the selected cycle on return", async () => {
    const record = {
      id: "rec-1",
      cycle_id: "cycle-1",
      sequence: 1,
      request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "hello", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    vi.mocked(atria.listCycles).mockResolvedValue(["cycle-1"]);
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockResolvedValue([record]);
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("hi")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Interaction details"));
    await waitFor(() => expect(document.querySelector(".details-panel")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Settings"));
    await waitFor(() => expect(document.querySelector(".settings-screen")).toBeInTheDocument());
    expect(document.querySelector(".details-panel")).not.toBeInTheDocument();

    fireEvent.click(screen.getByText("Atria"));
    await waitFor(() => expect(document.querySelector(".settings-screen")).not.toBeInTheDocument());
    expect(screen.getAllByText("hi").length).toBeGreaterThan(0);
    expect(document.querySelector(".details-panel")).not.toBeInTheDocument();
  });

  it("closes an open Cycle Details panel when Settings is opened", async () => {
    const record = {
      id: "rec-1",
      cycle_id: "cycle-1",
      sequence: 1,
      request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
      result: { output: "hello", status: "success", metrics: null },
      created_at: new Date().toISOString(),
    };
    vi.mocked(atria.listCycles).mockResolvedValue(["cycle-1"]);
    vi.mocked(atria.listModels).mockResolvedValue(FAKE_MODELS);
    vi.mocked(atria.listByCycle).mockResolvedValue([record]);
    vi.mocked(atria.getCycleSummary).mockResolvedValue({
      cycle_id: "cycle-1",
      models_used: ["gpt-4o-mini"],
      status: "completed",
      started_at: new Date().toISOString(),
      last_activity_at: new Date().toISOString(),
      total_duration: 1,
      total_input_tokens: 1,
      total_output_tokens: 1,
      total_cost: "0.01",
      interaction_count: 1,
      interactions_with_unknown_cost: 0,
    });
    vi.mocked(atria.getCredentialStatus).mockResolvedValue({
      configured: false,
      status: "not_configured",
      masked_preview: null,
    });

    render(<App />);
    await waitFor(() => expect(screen.getByText("hi")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Cycle details" }));
    await waitFor(() => expect(document.querySelector(".details-panel")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Settings"));
    await waitFor(() => expect(document.querySelector(".settings-screen")).toBeInTheDocument());
    expect(document.querySelector(".details-panel")).not.toBeInTheDocument();
  });
});
