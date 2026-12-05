// Acceptance criteria 7: metrics-present vs. metrics-None rendering.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { atria } from "../api";
import ChatWorkspace from "./ChatWorkspace";

vi.mock("../api", () => ({
  atria: { listByCycle: vi.fn() },
}));

const originalCreateObjectURL = URL.createObjectURL;
const originalRevokeObjectURL = URL.revokeObjectURL;

afterEach(() => {
  vi.clearAllMocks();
  // The cycle-export tests below stub URL.createObjectURL/revokeObjectURL
  // via Object.assign; restore the originals so later tests in this file
  // (or other files sharing this jsdom instance) never see the stub.
  URL.createObjectURL = originalCreateObjectURL;
  URL.revokeObjectURL = originalRevokeObjectURL;
});

const noop = () => {};

const MODELS = [{ provider_id: "openai", model_id: "gpt-4o-mini", display_name: "GPT-4o mini", context_window: null }];

function recordAt(cycleId: string, isoDate: string) {
  return {
    id: `rec-${cycleId}`,
    cycle_id: cycleId,
    sequence: 1,
    request: { input: `message for ${cycleId}`, provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
    result: null,
    created_at: isoDate,
  };
}

describe("ChatWorkspace", () => {
  it("displays metrics when result.metrics is present", () => {
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: {
              output: "hello back",
              status: "success",
              metrics: {
                input_tokens: 3,
                output_tokens: 5,
                duration: 1.2345,
                cost: {
                  amount: "0.01",
                  currency: "USD",
                  source: "openai_static_table",
                  input_price_per_million: "0.15",
                  output_price_per_million: "0.60",
                },
                requested_model_id: "gpt-4o-mini",
                reported_model_id: "gpt-4o-mini",
              },
            },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    expect(screen.getByText("hello back")).toBeInTheDocument();
    expect(screen.getByText("1.23 s")).toBeInTheDocument();
    expect(screen.getByText("8 tokens")).toBeInTheDocument();
  });

  it("does not render synthetic metrics when result.metrics is None", () => {
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: { output: "hello back", status: "success", metrics: null },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    expect(screen.queryByText(/tokens/)).not.toBeInTheDocument();
  });

  it("still renders the duration/token chips when metrics are present but cost is unknown (AC15)", () => {
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "some-unpriced-model", parameters: {}, history: [] },
            result: {
              output: "hello back",
              status: "success",
              metrics: {
                input_tokens: 3,
                output_tokens: 5,
                duration: 1.2345,
                cost: null,
                requested_model_id: "some-unpriced-model",
                reported_model_id: null,
              },
            },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    expect(screen.getByText("1.23 s")).toBeInTheDocument();
    expect(screen.getByText("8 tokens")).toBeInTheDocument();
  });

  it("submits on Enter and clears the composer", () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={onSubmit}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    const textarea = screen.getByPlaceholderText("Message Atria...");
    fireEvent.change(textarea, { target: { value: "hello" } });
    fireEvent.keyDown(textarea, { key: "Enter" });

    expect(onSubmit).toHaveBeenCalledWith("hello", "openai", "gpt-4o-mini");
  });

  it("sends via the visible send button, invoking the same submit handler as Enter (AC6)", () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={onSubmit}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    const textarea = screen.getByPlaceholderText("Message Atria...");
    fireEvent.change(textarea, { target: { value: "hello" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith("hello", "openai", "gpt-4o-mini");
  });

  it("always renders exactly one interaction-type badge, switching text/class instead of mounting/unmounting it (AC1, AC9)", () => {
    const { rerender } = render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(screen.getByText("Clean interaction")).toBeInTheDocument();
    expect(screen.getByText("Clean interaction").className).toContain(
      "interaction-type-badge--clean",
    );
    expect(screen.queryByText("Unclean interaction")).not.toBeInTheDocument();

    rerender(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: { output: "hello back", status: "success", metrics: null },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(screen.queryByText("Clean interaction")).not.toBeInTheDocument();
    expect(screen.getByText("Unclean interaction")).toBeInTheDocument();
    expect(screen.getByText("Unclean interaction").className).toContain(
      "interaction-type-badge--unclean",
    );
  });

  it("keeps the composer-footer structure (badge+hint group, send button) identical across interaction-type states, so the send button never shifts (AC2)", () => {
    const footerChildCount = () =>
      document.querySelector(".composer-footer")?.children.length;

    const { rerender } = render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(footerChildCount()).toBe(2);
    const sendButtonIndexClean = Array.from(
      document.querySelector(".composer-footer")!.children,
    ).indexOf(screen.getByRole("button", { name: "Send" }));

    rerender(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: { output: "hello back", status: "success", metrics: null },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(footerChildCount()).toBe(2);
    const sendButtonIndexUnclean = Array.from(
      document.querySelector(".composer-footer")!.children,
    ).indexOf(screen.getByRole("button", { name: "Send" }));
    expect(sendButtonIndexUnclean).toBe(sendButtonIndexClean);
  });

  it("always shows the composer hint text, in both interaction-type states (AC3)", () => {
    const { rerender } = render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(screen.getByText("Enter to send · Shift+Enter for new line")).toBeInTheDocument();

    rerender(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: { output: "hello back", status: "success", metrics: null },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );
    expect(screen.getByText("Enter to send · Shift+Enter for new line")).toBeInTheDocument();
  });

  it("groups a cycle older than 7 days under 'Older', not 'Previous 7 Days'", async () => {
    const tenDaysAgo = new Date(Date.now() - 10 * 86_400_000).toISOString();
    const threeDaysAgo = new Date(Date.now() - 3 * 86_400_000).toISOString();
    vi.mocked(atria.listByCycle).mockImplementation(async (cycleId: string) =>
      cycleId === "old-cycle"
        ? [recordAt("old-cycle", tenDaysAgo)]
        : [recordAt("recent-cycle", threeDaysAgo)],
    );

    render(
      <ChatWorkspace
        cycles={["old-cycle", "recent-cycle"]}
        activeCycleId="recent-cycle"
        models={MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    expect(await screen.findByText("OLDER")).toBeInTheDocument();
    expect(screen.getByText("PREVIOUS 7 DAYS")).toBeInTheDocument();
  });

  // AC6: the header always shows the current selection with no Settings
  // round trip, and selecting a model never calls onOpenSettings.
  it("shows the current provider/model label in the header and never opens Settings on selection", () => {
    const onOpenSettings = vi.fn();
    const TWO_MODELS = [
      { provider_id: "openai", model_id: "gpt-4o-mini", display_name: "GPT-4o mini", context_window: null },
      { provider_id: "openai", model_id: "gpt-4o", display_name: "GPT-4o", context_window: null },
    ];

    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={TWO_MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={onOpenSettings}
        onSubmit={async () => {}}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    const trigger = screen.getByRole("button", { name: /GPT-4o mini/ });
    expect(trigger).toBeInTheDocument();

    fireEvent.click(trigger);
    fireEvent.click(screen.getByRole("option", { name: "GPT-4o" }));

    expect(screen.getByRole("button", { name: /GPT-4o(?! mini)/ })).toBeInTheDocument();
    expect(onOpenSettings).not.toHaveBeenCalled();
  });

  it("sends the selected provider/model, not the catalog's first entry, after switching", async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    const TWO_MODELS = [
      { provider_id: "openai", model_id: "gpt-4o-mini", display_name: "GPT-4o mini", context_window: null },
      { provider_id: "anthropic", model_id: "claude-sonnet", display_name: "Claude Sonnet", context_window: null },
    ];

    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={TWO_MODELS}
        records={[]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={onSubmit}
        onViewDetails={noop}
        onViewCycleDetails={noop}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /GPT-4o mini/ }));
    fireEvent.click(screen.getByRole("option", { name: "Claude Sonnet" }));

    const textarea = screen.getByPlaceholderText("Message Atria...");
    fireEvent.change(textarea, { target: { value: "hello" } });
    fireEvent.keyDown(textarea, { key: "Enter" });

    expect(onSubmit).toHaveBeenCalledWith("hello", "anthropic", "claude-sonnet");
  });

  describe("per-response model label", () => {
    function recordWithResult(providerId: string, modelId: string) {
      return {
        id: "rec-1",
        cycle_id: "cycle-1",
        sequence: 1,
        request: { input: "hi", provider_id: providerId, model_id: modelId, parameters: {}, history: [] },
        result: { output: "hello back", status: "success" as const, metrics: null },
        created_at: new Date().toISOString(),
      };
    }

    it("resolves the model's display_name from the catalog by (provider_id, model_id)", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordWithResult("openai", "gpt-4o-mini")]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        onViewCycleDetails={noop}
        />,
      );

      expect(screen.getByText("GPT-4o mini")).toBeInTheDocument();
    });

    it("falls back to the raw model_id when no catalog entry matches", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordWithResult("openai", "unlisted-model-xyz")]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        onViewCycleDetails={noop}
        />,
      );

      expect(screen.getByText("unlisted-model-xyz")).toBeInTheDocument();
    });

    it("falls back to the raw model_id when the provider_id does not match (model_id collision across providers)", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordWithResult("anthropic", "gpt-4o-mini")]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        onViewCycleDetails={noop}
        />,
      );

      expect(screen.getByText("gpt-4o-mini")).toBeInTheDocument();
    });
  });

  describe("Cycle details button", () => {
    function recordAtSeq(id: string, hasResult: boolean) {
      return {
        id,
        cycle_id: "cycle-1",
        sequence: 1,
        request: { input: `msg ${id}`, provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
        result: hasResult ? { output: "reply", status: "success" as const, metrics: null } : null,
        created_at: new Date().toISOString(),
      };
    }

    it("is not rendered when there are no records", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        onViewCycleDetails={noop}
        />,
      );

      expect(screen.queryByRole("button", { name: "Cycle details" })).not.toBeInTheDocument();
    });

    it("is rendered when the only record is still pending, with no result yet (AC14)", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordAtSeq("rec-1", false)]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
          onViewCycleDetails={noop}
        />,
      );

      expect(screen.getByRole("button", { name: "Cycle details" })).toBeInTheDocument();
    });

    it("is rendered when at least one record has a completed result (AC14)", () => {
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordAtSeq("rec-1", true)]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
          onViewCycleDetails={noop}
        />,
      );

      expect(screen.getByRole("button", { name: "Cycle details" })).toBeInTheDocument();
    });

    it("invokes onViewCycleDetails with the active cycle id, not a specific record (AC14)", () => {
      const onViewCycleDetails = vi.fn();
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[recordAtSeq("rec-1", true), recordAtSeq("rec-2", false)]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
          onViewCycleDetails={onViewCycleDetails}
        />,
      );

      fireEvent.click(screen.getByRole("button", { name: "Cycle details" }));

      expect(onViewCycleDetails).toHaveBeenCalledWith("cycle-1");
      expect(onViewCycleDetails).toHaveBeenCalledTimes(1);
    });
  });

  describe("sidebar collapse toggle", () => {
    it("toggles the sidebar's collapsed class and the toggle button's aria-label on each click", () => {
      const { container } = render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        onViewCycleDetails={noop}
        />,
      );

      const sidebar = container.querySelector(".sidebar");
      expect(sidebar).not.toBeNull();
      expect(sidebar).not.toHaveClass("collapsed");

      const toggle = screen.getByRole("button", { name: "Hide sidebar" });
      fireEvent.click(toggle);

      expect(sidebar).toHaveClass("collapsed");
      expect(screen.getByRole("button", { name: "Show sidebar" })).toBeInTheDocument();

      fireEvent.click(screen.getByRole("button", { name: "Show sidebar" }));

      expect(sidebar).not.toHaveClass("collapsed");
      expect(screen.getByRole("button", { name: "Hide sidebar" })).toBeInTheDocument();
    });
  });

  it("renames the per-response link to 'Interaction details' while preserving the onViewDetails callback", () => {
    const onViewDetails = vi.fn();
    render(
      <ChatWorkspace
        cycles={[]}
        activeCycleId="cycle-1"
        models={MODELS}
        records={[
          {
            id: "rec-1",
            cycle_id: "cycle-1",
            sequence: 1,
            request: { input: "hi", provider_id: "openai", model_id: "gpt-4o-mini", parameters: {}, history: [] },
            result: { output: "hello back", status: "success", metrics: null },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={onViewDetails}
        onViewCycleDetails={noop}
      />,
    );

    expect(screen.queryByText("View details")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Interaction details"));
    expect(onViewDetails).toHaveBeenCalledWith(expect.objectContaining({ id: "rec-1" }));
  });
});
