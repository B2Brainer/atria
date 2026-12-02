// Increment F Acceptance Criteria 1, 7.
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
      metrics: { input_tokens: 3, output_tokens: 5, duration: 1.2345, cost: "0.01" },
    },
    created_at: new Date().toISOString(),
  };
}

describe("InteractionDetailsPanel", () => {
  it("renders Markdown content for input and output (AC1)", () => {
    render(<InteractionDetailsPanel record={markdownRecord()} onClose={() => {}} />);

    expect(screen.getByRole("heading", { level: 1, name: "Question" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1, name: "Answer" })).toBeInTheDocument();
    expect(screen.getByText("4").tagName).toBe("STRONG");
  });

  it("renders the four metrics inside .stat-tile elements with unchanged values (AC8)", () => {
    render(<InteractionDetailsPanel record={markdownRecord()} onClose={() => {}} />);

    expect(screen.getByText("Duration").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("1.23 s").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("Input tokens").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("3").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("Output tokens").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("5").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("Cost").closest(".stat-tile")).toBeInTheDocument();
    expect(screen.getByText("0.01").closest(".stat-tile")).toBeInTheDocument();
  });

  it("renders no delete/remove-record control (AC9)", () => {
    render(<InteractionDetailsPanel record={markdownRecord()} onClose={() => {}} />);

    expect(screen.queryByRole("button", { name: /delete/i })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /remove/i })).not.toBeInTheDocument();
    expect(screen.queryByText(/delete/i)).not.toBeInTheDocument();
  });

  it("copies the unmodified record JSON, independent of Markdown rendering (AC7)", () => {
    const writeText = vi.fn();
    Object.assign(navigator, { clipboard: { writeText } });
    const record = markdownRecord();

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: "Copy record" }));

    expect(writeText).toHaveBeenCalledWith(JSON.stringify(record));
    const copied = JSON.parse(writeText.mock.calls[0][0]);
    expect(copied.result.output).toBe(record.result!.output);
    expect(copied.request.input).toBe(record.request.input);
  });

  it("exports an unmodified record JSON Blob, independent of Markdown rendering (AC7)", async () => {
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

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    fireEvent.click(screen.getByRole("option", { name: "JSON" }));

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

  it("exports a Markdown file containing every record field (AC2)", async () => {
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
        metrics: { input_tokens: 512, output_tokens: 128, duration: 1.84, cost: "0.0007" },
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

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    fireEvent.click(screen.getByRole("option", { name: "Markdown" }));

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
    expect(exported).toContain(record.result!.metrics!.cost);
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

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    fireEvent.click(screen.getByRole("option", { name: "Markdown" }));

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

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);
    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    fireEvent.click(screen.getByRole("option", { name: "Markdown" }));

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

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);

    expect(() => {
      fireEvent.click(screen.getByRole("button", { name: /Export/ }));
      fireEvent.click(screen.getByRole("option", { name: "JSON" }));
    }).not.toThrow();

    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    expect(() => {
      fireEvent.click(screen.getByRole("option", { name: "Markdown" }));
    }).not.toThrow();

    const markdownExport = await capturedBlobs[1].text();
    expect(markdownExport).toContain(record.id);
    expect(markdownExport).toContain(record.request.provider_id);
    expect(markdownExport).toContain(record.request.input);
    expect(markdownExport).not.toContain("undefined");

    clickSpy.mockRestore();
  });

  it("opens a two-option export popover and closes it after a selection (AC5, AC6)", () => {
    const record = markdownRecord();
    Object.assign(URL, { createObjectURL: vi.fn(() => "blob:mock-url"), revokeObjectURL: vi.fn() });
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);

    expect(screen.queryByRole("button", { name: "Export JSON" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Export/ }));

    const options = screen.getAllByRole("option");
    expect(options).toHaveLength(2);
    expect(options[0]).toHaveTextContent("JSON");
    expect(options[1]).toHaveTextContent("Markdown");

    fireEvent.click(options[0]);
    expect(screen.queryByRole("option")).not.toBeInTheDocument();

    clickSpy.mockRestore();
  });

  it("owns its options under a listbox and dismisses on Escape after a mouse-opened trigger", () => {
    const record = markdownRecord();

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);

    const trigger = screen.getByRole("button", { name: /Export/ });
    fireEvent.click(trigger);
    expect(screen.getByRole("listbox", { name: "Export format" })).toBeInTheDocument();

    // A real browser click leaves focus on the clicked button (jsdom's
    // fireEvent.click does not move focus, so this is simulated explicitly)
    // — Escape is then dispatched from where focus actually is after the
    // interaction, not directly on the listbox.
    trigger.focus();
    expect(trigger).toHaveFocus();
    fireEvent.keyDown(trigger, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("dismisses on Escape when focus is on an option row", () => {
    const record = markdownRecord();

    render(<InteractionDetailsPanel record={record} onClose={() => {}} />);

    fireEvent.click(screen.getByRole("button", { name: /Export/ }));
    const row = screen.getByRole("option", { name: "JSON" });
    row.focus();

    fireEvent.keyDown(row, { key: "Escape" });
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });
});
