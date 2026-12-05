// Increment F Acceptance Criteria 1, 7; Increment 14 AC5-AC9, AC11.
import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import InteractionDetailsPanel from "./InteractionDetailsPanel";
import type { InteractionRecord } from "../../../shared/types";

afterEach(() => {
  vi.clearAllMocks();
});

function markdownRecord(): InteractionRecord {
  return {
    id: "rec-1",
    cycle_id: "cycle-1",
    sequence: 1,
    request: {
      input: "# Question\n\nWhat is **2 + 2**?",
      provider_id: "openai",
      model_id: "gpt-4o-mini",
      parameters: {},
      history: [],
    },
    result: {
      output: "# Answer\n\nIt is **4**.",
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
  };
}

function recordWithUnknownCost(): InteractionRecord {
  return {
    id: "rec-unknown-cost",
    cycle_id: "cycle-1",
    sequence: 1,
    request: {
      input: "What's next?",
      provider_id: "openai",
      model_id: "some-unpriced-model",
      parameters: {},
      history: [],
    },
    result: {
      output: "Here you go.",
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
  };
}

describe("InteractionDetailsPanel", () => {
  it("renders Markdown content for input and output (AC1)", () => {
    render(
      <InteractionDetailsPanel record={markdownRecord()} interactionType="clean" onClose={() => {}} />,
    );

    expect(screen.getByRole("heading", { level: 1, name: "Question" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Answer" })).toBeInTheDocument();
    expect(screen.getByText("4").tagName).toBe("STRONG");
  });

  it("renders the four metrics inside .stat-tile elements with unchanged values, laid out as a single row (AC6, AC8)", () => {
    render(
      <InteractionDetailsPanel record={markdownRecord()} interactionType="clean" onClose={() => {}} />,
    );

    const grid = document.querySelector(".stat-tile-grid");
    expect(grid).toBeInTheDocument();
    const tileLabels = Array.from(grid?.querySelectorAll(".stat-tile-label") ?? []).map(
      (el) => el.textContent,
    );
    expect(tileLabels).toEqual(["Time", "Input", "Output", "Cost"]);
    const tileValues = Array.from(grid?.querySelectorAll(".stat-tile-value") ?? []).map(
      (el) => el.textContent,
    );
    expect(tileValues).toEqual(["1.23 s", "3", "5", "0.01"]);
  });

  it("renders tokens/duration and an explicit unknown-cost indicator when cost is null (AC15)", () => {
    render(
      <InteractionDetailsPanel
        record={recordWithUnknownCost()}
        interactionType="clean"
        onClose={() => {}}
      />,
    );

    const grid = document.querySelector(".stat-tile-grid");
    const tileValues = Array.from(grid?.querySelectorAll(".stat-tile-value") ?? []).map(
      (el) => el.textContent,
    );
    expect(tileValues).toEqual(["1.23 s", "3", "5", "Cost unknown"]);
    expect(document.body.textContent).not.toContain("undefined");
  });

  it("renders no delete/remove-record control (AC9 historical)", () => {
    render(
      <InteractionDetailsPanel record={markdownRecord()} interactionType="clean" onClose={() => {}} />,
    );

    expect(screen.queryByRole("button", { name: /delete/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /remove/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/delete/i)).not.toBeInTheDocument();
  });

  it("renders Overview rows including Created and Type, for both interaction-type states (AC5)", () => {
    const cleanRecord = { ...markdownRecord(), sequence: 1 };
    const { unmount } = render(
      <InteractionDetailsPanel record={cleanRecord} interactionType="clean" onClose={() => {}} />,
    );

    expect(screen.getByText("Provider")).toBeInTheDocument();
    expect(screen.getByText("openai")).toBeInTheDocument();
    expect(screen.getByText("Model")).toBeInTheDocument();
    expect(screen.getByText("gpt-4o-mini")).toBeInTheDocument();
    expect(screen.getByText("Status")).toBeInTheDocument();
    expect(screen.getByText("success")).toBeInTheDocument();
    expect(screen.getByText("ID")).toBeInTheDocument();
    expect(screen.getByText(cleanRecord.id)).toBeInTheDocument();
    expect(screen.getByText("Created")).toBeInTheDocument();
    expect(screen.getByText(cleanRecord.created_at)).toBeInTheDocument();
    expect(screen.getByText("Type")).toBeInTheDocument();
    expect(screen.getByText("Clean interaction")).toBeInTheDocument();
    unmount();

    const uncleanRecord = { ...markdownRecord(), sequence: 3 };
    render(
      <InteractionDetailsPanel record={uncleanRecord} interactionType="unclean" onClose={() => {}} />,
    );
    expect(screen.getByText("Unclean interaction")).toBeInTheDocument();
  });

  it("copies the unmodified record JSON, independent of Markdown rendering (AC7, AC8)", () => {
    const writeText = vi.fn();
    Object.assign(navigator, { clipboard: { writeText } });
    const record = markdownRecord();

    render(<InteractionDetailsPanel record={record} interactionType="clean" onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy record" }));

    expect(writeText).toHaveBeenCalledWith(JSON.stringify(record));
    const copied = JSON.parse(writeText.mock.calls[0][0]);
    expect(copied.result.output).toBe(record.result!.output);
    expect(copied.request.input).toBe(record.request.input);
  });

  it("exports an unmodified record JSON Blob via the always-visible Export .json button (AC7)", async () => {
    const record = markdownRecord();
    const capturedBlobs: Blob[] = [];
    const createObjectURL = vi.fn((blob: Blob) => {
      capturedBlobs.push(blob);
      return "blob:mock-url";
    });
    const revokeObjectURL = vi.fn();
    Object.assign(URL, { createObjectURL, revokeObjectURL });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} interactionType="clean" onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Export .json" }));

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(capturedBlobs).toHaveLength(1);
    expect(capturedBlobs[0].type).toBe("application/json");
    const exportedText = await capturedBlobs[0].text();
    const exported = JSON.parse(exportedText);
    expect(exported.result.output).toBe(record.result!.output);
    expect(exported.request.input).toBe(record.request.input);
    expect(exportedText).toBe(JSON.stringify(record, null, 2));
    expect(clickSpy.mock.instances[0]).toHaveProperty("download", `${record.id}.json`);

    clickSpy.mockRestore();
  });

  it("exports a Markdown file containing every record field via the always-visible Export .md button (AC2, AC7)", async () => {
    const record: InteractionRecord = {
      id: "rec-2",
      cycle_id: "cycle-2",
      sequence: 3,
      request: {
        input: "What's next?",
        provider_id: "openai",
        model_id: "gpt-4o-mini",
        parameters: { temperature: 0.2 },
        history: [{ input: "Hello", output: "Hi, how can I help?" }],
      },
      result: {
        output: "Here you go.",
        status: "completed",
        metrics: {
          input_tokens: 512,
          output_tokens: 128,
          duration: 1.84,
          cost: {
            amount: "0.0007",
            currency: "USD",
            source: "openai_static_table",
            input_price_per_million: "0.15",
            output_price_per_million: "0.60",
          },
          requested_model_id: "gpt-4o-mini",
          reported_model_id: "gpt-4o-mini",
        },
      },
      created_at: "2026-12-01T14:03:22.104Z",
    };
    const capturedBlobs: Blob[] = [];
    const createObjectURL = vi.fn((blob: Blob) => {
      capturedBlobs.push(blob);
      return "blob:mock-url";
    });
    Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn() });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} interactionType="unclean" onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Export .md" }));

    expect(capturedBlobs).toHaveLength(1);
    expect(capturedBlobs[0].type).toBe("text/markdown");
    const exported = await capturedBlobs[0].text();

    expect(exported).toContain(record.id);
    expect(exported).toContain(record.cycle_id);
    expect(exported).toContain(String(record.sequence));
    expect(exported).toContain(record.created_at);
    expect(exported).toContain(record.request.provider_id);
    expect(exported).toContain(record.request.model_id);
    expect(exported).toContain(record.result!.status);
    expect(exported).toContain(String(record.result!.metrics!.input_tokens));
    expect(exported).toContain(String(record.result!.metrics!.output_tokens));
    expect(exported).toContain(String(record.result!.metrics!.duration));
    expect(exported).toContain(record.result!.metrics!.cost!.amount);
    expect(exported).toContain("temperature");
    expect(exported).toContain("Hello");
    expect(exported).toContain("Hi, how can I help?");
    expect(exported).toContain(record.request.input);
    expect(exported).toContain(record.result!.output);
    expect(clickSpy.mock.instances[0]).toHaveProperty("download", `${record.id}.md`);

    clickSpy.mockRestore();
  });

  it("widens the parameters code fence when a parameter value contains backticks", async () => {
    const record: InteractionRecord = {
      ...markdownRecord(),
      request: {
        ...markdownRecord().request,
        parameters: { note: "```escape attempt```" },
      },
    };
    const capturedBlobs: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: vi.fn((blob: Blob) => {
        capturedBlobs.push(blob);
        return "blob:mock-url";
      }),
      revokeObjectURL: vi.fn(),
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} interactionType="clean" onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Export .md" }));

    const exported = await capturedBlobs[0].text();
    const fenceLines = exported.split("\n").filter((line) => /^`{3,}json$/.test(line));
    expect(fenceLines.length).toBeGreaterThan(0);
    const fenceLength = fenceLines[0].length - "json".length;
    expect(fenceLength).toBeGreaterThan(3);
    expect(exported).toContain("```escape attempt```");

    clickSpy.mockRestore();
  });

  it("reproduces a fenced code block and a math expression byte-for-byte (AC3)", async () => {
    const codeAndMath = "Here is code:\n\n```python\nprint('hi')\n```\n\nAnd math: $E = mc^2$.";
    const record: InteractionRecord = {
      ...markdownRecord(),
      result: { output: codeAndMath, status: "completed", metrics: null },
    };
    const capturedBlobs: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: vi.fn((blob: Blob) => {
        capturedBlobs.push(blob);
        return "blob:mock-url";
      }),
      revokeObjectURL: vi.fn(),
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} interactionType="clean" onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Export .md" }));

    const exported = await capturedBlobs[0].text();
    expect(exported).toContain(codeAndMath);

    clickSpy.mockRestore();
  });

  it("exports a pending record (no result) without throwing, in both formats (AC4)", async () => {
    const record: InteractionRecord = {
      id: "rec-pending",
      cycle_id: "cycle-pending",
      sequence: 1,
      request: {
        input: "Still waiting",
        provider_id: "openai",
        model_id: "gpt-4o-mini",
        parameters: {},
        history: [],
      },
      result: null,
      created_at: new Date().toISOString(),
    };
    const capturedBlobs: Blob[] = [];
    Object.assign(URL, {
      createObjectURL: vi.fn((blob: Blob) => {
        capturedBlobs.push(blob);
        return "blob:mock-url";
      }),
      revokeObjectURL: vi.fn(),
    });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} interactionType="clean" onClose={() => {}} />);

    expect(() => {
      fireEvent.click(screen.getByRole("button", { name: "Export .json" }));
    }).not.toThrow();

    expect(() => {
      fireEvent.click(screen.getByRole("button", { name: "Export .md" }));
    }).not.toThrow();

    const markdownExport = await capturedBlobs[1].text();
    expect(markdownExport).toContain(record.id);
    expect(markdownExport).toContain(record.request.provider_id);
    expect(markdownExport).toContain(record.request.input);
    expect(markdownExport).not.toContain("undefined");

    clickSpy.mockRestore();
  });

  it("renders the bottom action row as Export .md, Export .json, Copy record, with Copy record styled secondary (AC8)", () => {
    render(
      <InteractionDetailsPanel record={markdownRecord()} interactionType="clean" onClose={() => {}} />,
    );

    const buttons = [
      screen.getByRole("button", { name: "Export .md" }),
      screen.getByRole("button", { name: "Export .json" }),
      screen.getByRole("button", { name: "Copy record" }),
    ];
    const container = buttons[0].parentElement;
    const order = Array.from(container?.children ?? []);
    expect(order.indexOf(buttons[0])).toBeLessThan(order.indexOf(buttons[1]));
    expect(order.indexOf(buttons[1])).toBeLessThan(order.indexOf(buttons[2]));
    expect(buttons[2].className).toContain("btn-secondary");
    expect(buttons[0].className).not.toContain("btn-secondary");
    expect(buttons[1].className).not.toContain("btn-secondary");
  });

  it("renders no export dropdown/popover state (AC7)", () => {
    render(
      <InteractionDetailsPanel record={markdownRecord()} interactionType="clean" onClose={() => {}} />,
    );

    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(screen.queryByRole("option")).not.toBeInTheDocument();
  });
});
