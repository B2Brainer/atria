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
    fireEvent.click(screen.getByRole("button", { name: "Export JSON" }));

    expect(createObjectURL).toHaveBeenCalledTimes(1);
    expect(capturedBlobs).toHaveLength(1);
    expect(capturedBlobs[0].type).toBe("application/json");
    const exportedText = await capturedBlobs[0].text();
    const exported = JSON.parse(exportedText);
    expect(exported.result.output).toBe(record.result!.output);
    expect(exported.request.input).toBe(record.request.input);
    expect(exportedText).toBe(JSON.stringify(record, null, 2));

    clickSpy.mockRestore();
  });
});
