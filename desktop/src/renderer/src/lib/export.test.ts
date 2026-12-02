// Increment — AI Usage Cycle Export, Acceptance Criteria 1-4.
import { describe, expect, it } from "vitest";

import { formatCycleAsJson, formatCycleAsMarkdown } from "./export";
import type { InteractionRecord } from "../../../shared/types";

function fixtureCycle(): InteractionRecord[] {
  return [
    {
      id: "rec-1",
      cycle_id: "cycle-1",
      sequence: 1,
      request: {
        input: "Hello",
        provider_id: "openai",
        model_id: "gpt-4o-mini",
        parameters: {},
        history: [],
      },
      result: {
        output: "Hi, how can I help?",
        status: "completed",
        metrics: { input_tokens: 12, output_tokens: 9, duration: 0.6, cost: "0.0001" },
      },
      created_at: "2026-12-01T14:01:10.000Z",
    },
    {
      id: "rec-2",
      cycle_id: "cycle-1",
      sequence: 2,
      request: {
        input: "Summarize the attached log, here is one with ```embedded backticks```.",
        provider_id: "anthropic",
        model_id: "claude-sonnet-5",
        parameters: { temperature: 0.2 },
        history: [{ input: "Hello", output: "Hi, how can I help?" }],
      },
      result: {
        output: "Here is code:\n\n```python\nprint('hi')\n```\n\nAnd math: $E = mc^2$.",
        status: "completed",
        metrics: { input_tokens: 512, output_tokens: 128, duration: 1.84, cost: "0.0007" },
      },
      created_at: "2026-12-01T14:03:22.104Z",
    },
    {
      id: "rec-3",
      cycle_id: "cycle-1",
      sequence: 3,
      request: {
        input: "Still waiting",
        provider_id: "anthropic",
        model_id: "claude-sonnet-5",
        parameters: {},
        history: [],
      },
      result: null,
      created_at: "2026-12-01T14:05:00.000Z",
    },
  ];
}

describe("formatCycleAsJson", () => {
  it("contains every record, unmodified, in sequence order (AC1)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsJson("cycle-1", records);
    const roundTripped = JSON.parse(JSON.stringify(exported, null, 2));

    expect(roundTripped.cycle_id).toBe("cycle-1");
    expect(roundTripped.interaction_count).toBe(3);
    expect(roundTripped.interaction_records).toHaveLength(3);
    roundTripped.interaction_records.forEach((record: InteractionRecord, index: number) => {
      expect(record).toEqual(records[index]);
    });
  });

  it("shows the differing provider/model of a mid-cycle switch (AC3)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsJson("cycle-1", records);

    expect(exported.interaction_records[0].request.provider_id).toBe("openai");
    expect(exported.interaction_records[1].request.provider_id).toBe("anthropic");
    expect(exported.interaction_records[2].request.provider_id).toBe("anthropic");
  });

  it("includes a pending record without a result (AC4)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsJson("cycle-1", records);

    expect(exported.interaction_records[2].result).toBeNull();
  });
});

describe("formatCycleAsMarkdown", () => {
  it("contains a section per record, in sequence, with complete fields (AC2)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    expect(exported.indexOf("rec-1")).toBeLessThan(exported.indexOf("rec-2"));
    expect(exported.indexOf("rec-2")).toBeLessThan(exported.indexOf("rec-3"));
    records.forEach((record) => {
      expect(exported).toContain(record.id);
      expect(exported).toContain(record.request.provider_id);
      expect(exported).toContain(record.request.model_id);
      expect(exported).toContain(record.request.input);
    });
    expect(exported).toContain(records[0].result!.output);
    expect(exported).toContain(records[1].result!.output);
  });

  it("reproduces a fenced code block and a math expression byte-for-byte (AC2)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    expect(exported).toContain("Here is code:\n\n```python\nprint('hi')\n```\n\nAnd math: $E = mc^2$.");
  });

  it("widens the parameters fence past embedded backticks for the affected interaction", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    expect(exported).toContain("```embedded backticks```");
  });

  it("shows the differing provider/model of a mid-cycle switch (AC3)", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    const firstIndex = exported.indexOf("openai / gpt-4o-mini");
    const secondIndex = exported.indexOf("anthropic / claude-sonnet-5");
    expect(firstIndex).toBeGreaterThanOrEqual(0);
    expect(secondIndex).toBeGreaterThan(firstIndex);
  });

  it("renders a pending record without throwing and without an Output section for it (AC4)", () => {
    const records = fixtureCycle();

    expect(() => formatCycleAsMarkdown("cycle-1", records)).not.toThrow();
    const exported = formatCycleAsMarkdown("cycle-1", records);
    expect(exported).toContain("Still waiting");
    expect(exported).toContain("- **Status:** pending");
    expect(exported).not.toContain("undefined");
  });
});
