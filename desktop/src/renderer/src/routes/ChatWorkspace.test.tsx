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
              metrics: { input_tokens: 3, output_tokens: 5, duration: 1.2345, cost: "0.01" },
            },
            created_at: new Date().toISOString(),
          },
        ]}
        onNewInteraction={noop}
        onSelectCycle={noop}
        onOpenSettings={noop}
        onSubmit={async () => {}}
        onViewDetails={noop}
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
      />,
    );

    expect(screen.queryByText(/tokens/)).not.toBeInTheDocument();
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
      />,
    );

    expect(await screen.findByText("OLDER")).toBeInTheDocument();
    expect(screen.getByText("PREVIOUS 7 DAYS")).toBeInTheDocument();
  });

  describe("cycle export", () => {
    function renderWithOneCycle(onSelectCycle = noop) {
      vi.mocked(atria.listByCycle).mockImplementation(async () => [recordAt("cycle-a", new Date().toISOString())]);
      return render(
        <ChatWorkspace
          cycles={["cycle-a"]}
          activeCycleId="cycle-a"
          models={MODELS}
          records={[]}
          onNewInteraction={noop}
          onSelectCycle={onSelectCycle}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        />,
      );
    }

    it("exports the cycle as JSON with complete Blob content, for any sidebar entry (AC1, AC5)", async () => {
      renderWithOneCycle();
      await screen.findByText(/message for cycle-a/);
      const capturedBlobs: Blob[] = [];
      Object.assign(URL, {
        createObjectURL: vi.fn((blob: Blob) => {
          capturedBlobs.push(blob);
          return "blob:mock-url";
        }),
        revokeObjectURL: vi.fn(),
      });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-a" }));
      fireEvent.click(screen.getByRole("option", { name: "JSON" }));

      await vi.waitFor(() => expect(capturedBlobs).toHaveLength(1));
      expect(capturedBlobs[0].type).toBe("application/json");
      const exported = JSON.parse(await capturedBlobs[0].text());
      expect(exported.cycle_id).toBe("cycle-a");
      expect(exported.interaction_count).toBe(1);
      expect(exported.interaction_records[0].request.input).toBe("message for cycle-a");
      expect(clickSpy.mock.instances[0]).toHaveProperty("download", "cycle-a.json");

      clickSpy.mockRestore();
    });

    it("exports the cycle as Markdown with complete Blob content (AC2)", async () => {
      renderWithOneCycle();
      await screen.findByText(/message for cycle-a/);
      const capturedBlobs: Blob[] = [];
      Object.assign(URL, {
        createObjectURL: vi.fn((blob: Blob) => {
          capturedBlobs.push(blob);
          return "blob:mock-url";
        }),
        revokeObjectURL: vi.fn(),
      });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-a" }));
      fireEvent.click(screen.getByRole("option", { name: "Markdown" }));

      await vi.waitFor(() => expect(capturedBlobs).toHaveLength(1));
      expect(capturedBlobs[0].type).toBe("text/markdown");
      const exported = await capturedBlobs[0].text();
      expect(exported).toContain("cycle-a");
      expect(exported).toContain("message for cycle-a");
      expect(clickSpy.mock.instances[0]).toHaveProperty("download", "cycle-a.md");

      clickSpy.mockRestore();
    });

    it("exports a non-active sidebar entry, not only the currently active cycle (AC5)", async () => {
      vi.mocked(atria.listByCycle).mockImplementation(async (cycleId: string) => [
        recordAt(cycleId, new Date().toISOString()),
      ]);

      render(
        <ChatWorkspace
          cycles={["cycle-active", "cycle-other"]}
          activeCycleId="cycle-active"
          models={MODELS}
          records={[]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        />,
      );
      await screen.findByText(/message for cycle-other/);
      const capturedBlobs: Blob[] = [];
      Object.assign(URL, {
        createObjectURL: vi.fn((blob: Blob) => {
          capturedBlobs.push(blob);
          return "blob:mock-url";
        }),
        revokeObjectURL: vi.fn(),
      });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-other" }));
      fireEvent.click(screen.getByRole("option", { name: "JSON" }));

      await vi.waitFor(() => expect(capturedBlobs).toHaveLength(1));
      expect(atria.listByCycle).toHaveBeenCalledWith("cycle-other");
      const exported = JSON.parse(await capturedBlobs[0].text());
      expect(exported.cycle_id).toBe("cycle-other");

      clickSpy.mockRestore();
    });

    it("never invokes onSelectCycle from the export trigger or popover, but still does from the rest of the row (AC6)", async () => {
      const onSelectCycle = vi.fn();
      renderWithOneCycle(onSelectCycle);
      await screen.findByText(/message for cycle-a/);
      Object.assign(URL, { createObjectURL: vi.fn(() => "blob:mock-url"), revokeObjectURL: vi.fn() });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-a" }));
      expect(onSelectCycle).not.toHaveBeenCalled();

      fireEvent.click(screen.getByRole("option", { name: "JSON" }));
      await vi.waitFor(() => expect(screen.queryByRole("option")).not.toBeInTheDocument());
      expect(onSelectCycle).not.toHaveBeenCalled();

      fireEvent.click(screen.getByText("message for cycle-a"));
      expect(onSelectCycle).toHaveBeenCalledWith("cycle-a");

      clickSpy.mockRestore();
    });

    it("issues no mutating atria call during export (AC9)", async () => {
      renderWithOneCycle();
      await screen.findByText(/message for cycle-a/);
      Object.assign(URL, { createObjectURL: vi.fn(() => "blob:mock-url"), revokeObjectURL: vi.fn() });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-a" }));
      fireEvent.click(screen.getByRole("option", { name: "JSON" }));
      await vi.waitFor(() => expect(clickSpy).toHaveBeenCalled());

      // The mocked `atria` module exposes only the read-only `listByCycle`
      // (see the `vi.mock("../api", ...)` above) — no mutating operation
      // (`initiate`, `setCredential`, etc.) is reachable from this test at
      // all, so the only call the export path can make is this one.
      expect(atria.listByCycle).toHaveBeenCalled();

      clickSpy.mockRestore();
    });

    it("closes the popover without downloading when retrieval fails, without throwing (AC10)", async () => {
      vi.mocked(atria.listByCycle).mockReset();
      vi.mocked(atria.listByCycle)
        .mockResolvedValueOnce([recordAt("cycle-a", new Date().toISOString())])
        .mockRejectedValueOnce(new Error("network error"));

      render(
        <ChatWorkspace
          cycles={["cycle-a"]}
          activeCycleId="cycle-a"
          models={MODELS}
          records={[]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={noop}
        />,
      );
      await screen.findByText(/message for cycle-a/);
      const createObjectURL = vi.fn(() => "blob:mock-url");
      Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() });
      const clickSpy = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});

      fireEvent.click(screen.getByRole("button", { name: "Export message for cycle-a" }));
      fireEvent.click(screen.getByRole("option", { name: "JSON" }));

      await vi.waitFor(() => expect(screen.queryByRole("option")).not.toBeInTheDocument());
      expect(createObjectURL).not.toHaveBeenCalled();

      clickSpy.mockRestore();
    });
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
        />,
      );

      expect(screen.queryByRole("button", { name: "Cycle details" })).not.toBeInTheDocument();
    });

    it("is not rendered when records exist but none has a result yet", () => {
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
        />,
      );

      expect(screen.queryByRole("button", { name: "Cycle details" })).not.toBeInTheDocument();
    });

    it("targets the most recent record with a result, not the last record overall, and not the first match", () => {
      const onViewDetails = vi.fn();
      render(
        <ChatWorkspace
          cycles={[]}
          activeCycleId="cycle-1"
          models={MODELS}
          records={[
            recordAtSeq("rec-1", true),
            recordAtSeq("rec-2", true),
            recordAtSeq("rec-3", false),
          ]}
          onNewInteraction={noop}
          onSelectCycle={noop}
          onOpenSettings={noop}
          onSubmit={async () => {}}
          onViewDetails={onViewDetails}
        />,
      );

      const button = screen.getByRole("button", { name: "Cycle details" });
      fireEvent.click(button);

      expect(onViewDetails).toHaveBeenCalledWith("rec-2");
      expect(onViewDetails).toHaveBeenCalledTimes(1);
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
      />,
    );

    expect(screen.queryByText("View details")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Interaction details"));
    expect(onViewDetails).toHaveBeenCalledWith("rec-1");
  });
});
