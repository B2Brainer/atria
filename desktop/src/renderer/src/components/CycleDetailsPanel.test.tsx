// Increment 15 acceptance criteria 5, 6, 9, 10: CycleDetailsPanel structure,
// interaction navigation, export parity, and the delete-cycle UI flow.
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { atria } from "../api";
import CycleDetailsPanel from "./CycleDetailsPanel";
import { formatCycleAsJson, formatCycleAsMarkdown } from "../lib/export";

vi.mock("../api", () => ({
  atria: {
    getCycleSummary: vi.fn(),
    listByCycle: vi.fn(),
    deleteCycle: vi.fn(),
  },
}));

const noop = () => {};

const MODELS = [
  { provider_id: "anthropic", model_id: "claude-sonnet", display_name: "Claude Sonnet 5.5", context_window: null },
  { provider_id: "anthropic", model_id: "claude-haiku", display_name: "Claude Haiku 5.5", context_window: null },
];

function record(id: string, sequence: number, modelId: string, hasResult: boolean) {
  return {
    id,
    cycle_id: "cycle-1",
    sequence,
    request: {
      input: `message ${sequence}`,
      provider_id: "anthropic",
      model_id: modelId,
      parameters: {},
      history: [],
    },
    result: hasResult
      ? {
          output: "reply",
          status: "success" as const,
          metrics: {
            input_tokens: 10,
            output_tokens: 20,
            duration: 1.5,
            cost: {
              amount: "0.02",
              currency: "USD",
              source: "perplexity_catalog",
              input_price_per_million: "1.4",
              output_price_per_million: "4.4",
            },
            requested_model_id: modelId,
            reported_model_id: modelId,
          },
        }
      : null,
    created_at: new Date(2026, 10, 20, 10, 40 + sequence).toISOString(),
  };
}

const SUMMARY = {
  cycle_id: "cycle-1",
  models_used: ["claude-sonnet", "claude-haiku"],
  status: "completed" as const,
  started_at: "2026-11-20T10:42:00.000Z",
  last_activity_at: "2026-11-20T10:49:00.000Z",
  total_duration: 9.1,
  total_input_tokens: 168,
  total_output_tokens: 1042,
  total_cost: "1.00177",
  interaction_count: 3,
  interactions_with_unknown_cost: 0,
};

const RECORDS = [
  record("rec-1", 1, "claude-sonnet", true),
  record("rec-2", 2, "claude-sonnet", true),
  record("rec-3", 3, "claude-haiku", true),
];

afterEach(() => {
  vi.clearAllMocks();
});

function renderPanel(props: Partial<React.ComponentProps<typeof CycleDetailsPanel>> = {}) {
  vi.mocked(atria.getCycleSummary).mockResolvedValue(SUMMARY);
  vi.mocked(atria.listByCycle).mockResolvedValue(RECORDS);
  return render(
    <CycleDetailsPanel
      cycleId="cycle-1"
      models={MODELS}
      onClose={noop}
      onViewDetails={noop}
      onDeleted={noop}
      {...props}
    />,
  );
}

describe("CycleDetailsPanel", () => {
  it("renders Overview, Cycle Metrics, and Interactions matching the fetched summary/records (AC5)", async () => {
    renderPanel();

    await screen.findByText("Cycle details");
    expect(await screen.findByText("Completed")).toBeInTheDocument();
    expect(screen.getByText("cycle-1")).toBeInTheDocument();
    expect(screen.getByText("Claude Sonnet 5.5, Claude Haiku 5.5")).toBeInTheDocument();
    expect(screen.getByText("9.10 s")).toBeInTheDocument();
    expect(screen.getByText("168")).toBeInTheDocument();
    expect(screen.getByText("1042")).toBeInTheDocument();
    expect(screen.getByText("1.00177")).toBeInTheDocument();
    expect(screen.getByText("1210")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    expect(screen.getByText("#1")).toBeInTheDocument();
    expect(screen.getByText("#2")).toBeInTheDocument();
    expect(screen.getByText("#3")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export .md" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export .json" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete cycle" })).toHaveClass("btn-danger");
  });

  it("surfaces interactions_with_unknown_cost next to total_cost, so a partial total is never presented as complete (AC15)", async () => {
    vi.mocked(atria.getCycleSummary).mockResolvedValue({
      ...SUMMARY,
      total_cost: "0.50",
      interactions_with_unknown_cost: 1,
    });
    vi.mocked(atria.listByCycle).mockResolvedValue(RECORDS);
    render(
      <CycleDetailsPanel
        cycleId="cycle-1"
        models={MODELS}
        onClose={noop}
        onViewDetails={noop}
        onDeleted={noop}
      />,
    );

    await screen.findByText("Cycle details");
    expect(screen.getByText("0.50")).toBeInTheDocument();
    expect(screen.getByText(/1 interaction — total cost is partial/)).toBeInTheDocument();
  });

  it("invokes onViewDetails with the exact record id for each row (AC6)", async () => {
    const onViewDetails = vi.fn();
    renderPanel({ onViewDetails });

    await screen.findByText("#1");
    const links = screen.getAllByText("View details");
    fireEvent.click(links[1]);

    expect(onViewDetails).toHaveBeenCalledWith(expect.objectContaining({ id: "rec-2" }));
    expect(onViewDetails).toHaveBeenCalledTimes(1);
  });

  it("fetches the target cycle independently via the bridge, not a caller-provided record list (AC7)", async () => {
    renderPanel();

    await waitFor(() => {
      expect(atria.getCycleSummary).toHaveBeenCalledWith("cycle-1");
      expect(atria.listByCycle).toHaveBeenCalledWith("cycle-1");
    });
  });

  it("exports .md/.json content equal to the shared lib/export.ts formatters (AC9)", async () => {
    renderPanel();
    await screen.findByText("#1");
    const capturedBlobs: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: vi.fn((blob: Blob) => {
        capturedBlobs.push(blob);
        return "blob:mock-url";
      }),
      revokeObjectURL: vi.fn(),
    });
    const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

    fireEvent.click(screen.getByRole("button", { name: "Export .json" }));
    fireEvent.click(screen.getByRole("button", { name: "Export .md" }));

    await vi.waitFor(() => expect(capturedBlobs).toHaveLength(2));
    const jsonExported = await capturedBlobs[0].text();
    const mdExported = await capturedBlobs[1].text();
    expect(jsonExported).toBe(JSON.stringify(formatCycleAsJson("cycle-1", RECORDS), null, 2));
    expect(mdExported).toBe(formatCycleAsMarkdown("cycle-1", RECORDS));

    clickSpy.mockRestore();
  });

  it("confirms before deleting, calls deleteCycle, and reports completion via onDeleted (AC10)", async () => {
    const onDeleted = vi.fn();
    vi.mocked(atria.deleteCycle).mockResolvedValue({ success: true });
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    renderPanel({ onDeleted });
    await screen.findByText("#1");

    fireEvent.click(screen.getByRole("button", { name: "Delete cycle" }));

    await waitFor(() => expect(atria.deleteCycle).toHaveBeenCalledWith("cycle-1"));
    expect(onDeleted).toHaveBeenCalledWith("cycle-1");

    confirmSpy.mockRestore();
  });

  it("makes no bridge call and leaves the panel unchanged when the confirm dialog is cancelled (AC10)", async () => {
    const onDeleted = vi.fn();
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(false);
    renderPanel({ onDeleted });
    await screen.findByText("#1");

    fireEvent.click(screen.getByRole("button", { name: "Delete cycle" }));

    expect(atria.deleteCycle).not.toHaveBeenCalled();
    expect(onDeleted).not.toHaveBeenCalled();
    expect(screen.getByText("Cycle details")).toBeInTheDocument();

    confirmSpy.mockRestore();
  });

  it("surfaces a fetch failure via an error banner instead of an unhandled rejection", async () => {
    vi.mocked(atria.getCycleSummary).mockRejectedValue(new Error("network error"));
    vi.mocked(atria.listByCycle).mockResolvedValue(RECORDS);
    render(
      <CycleDetailsPanel
        cycleId="cycle-1"
        models={MODELS}
        onClose={noop}
        onViewDetails={noop}
        onDeleted={noop}
      />,
    );

    expect(await screen.findByText("network error")).toBeInTheDocument();
    expect(document.querySelector(".error-banner")).toBeInTheDocument();
  });

  it("renders a non-Error rejection's string form via the error banner, not a stuck loading stub", async () => {
    vi.mocked(atria.getCycleSummary).mockRejectedValue("plain string rejection");
    vi.mocked(atria.listByCycle).mockResolvedValue(RECORDS);
    render(
      <CycleDetailsPanel
        cycleId="cycle-1"
        models={MODELS}
        onClose={noop}
        onViewDetails={noop}
        onDeleted={noop}
      />,
    );

    expect(await screen.findByText("plain string rejection")).toBeInTheDocument();
  });

  it("surfaces a failed delete via an error banner and does not call onDeleted", async () => {
    const onDeleted = vi.fn();
    vi.mocked(atria.deleteCycle).mockRejectedValue(new Error("delete failed"));
    const confirmSpy = vi.spyOn(window, "confirm").mockReturnValue(true);
    renderPanel({ onDeleted });
    await screen.findByText("#1");

    fireEvent.click(screen.getByRole("button", { name: "Delete cycle" }));

    expect(await screen.findByText("delete failed")).toBeInTheDocument();
    expect(onDeleted).not.toHaveBeenCalled();

    confirmSpy.mockRestore();
  });
});
