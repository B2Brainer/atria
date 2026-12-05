// Increment — AI Usage Cycle Export, Acceptance Criteria 1-4.
import { describe, expect, it } from "vitest";

import { formatCycleAsJson, formatCycleAsMarkdown, formatRecordAsMarkdown } from "./export";
import type { CostInfo, InteractionRecord } from "../../../shared/types";

function fixtureCost(amount: string): CostInfo {
  return {
    amount,
    currency: "USD",
    source: "openai_static_table",
    input_price_per_million: "0.15",
    output_price_per_million: "0.60",
  };
}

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
        metrics: {
          input_tokens: 12,
          output_tokens: 9,
          duration: 0.6,
          cost: fixtureCost("0.0001"),
          requested_model_id: "gpt-4o-mini",
          reported_model_id: "gpt-4o-mini",
        },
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
        parameters: { note: "```escape attempt```" },
        history: [{ input: "Hello", output: "Hi, how can I help?" }],
      },
      result: {
        output: "Here is code:\n\n```python\nprint('hi')\n```\n\nAnd math: $E = mc^2$.",
        status: "completed",
        metrics: {
          input_tokens: 512,
          output_tokens: 128,
          duration: 1.84,
          cost: fixtureCost("0.0007"),
          requested_model_id: "claude-sonnet-5",
          reported_model_id: "claude-sonnet-5",
        },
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

describe("export parity for a Perplexity-sourced record (Expansion 05 AC16)", () => {
  function perplexityRecord(): InteractionRecord {
    return {
      id: "rec-perplexity",
      cycle_id: "cycle-1",
      sequence: 1,
      request: {
        input: "Hello from Perplexity",
        provider_id: "perplexity",
        model_id: "perplexity/glm-5.3",
        parameters: {},
        history: [],
      },
      result: {
        output: "Hi, I'm served through Perplexity's Orchestrator API.",
        status: "completed",
        metrics: {
          input_tokens: 20,
          output_tokens: 14,
          duration: 0.42,
          cost: fixtureCost("0.00006"),
          requested_model_id: "perplexity/glm-5.3",
          reported_model_id: "perplexity/glm-5.3",
        },
      },
      created_at: "2026-12-02T09:00:00.000Z",
    };
  }

  it("round-trips in JSON export with no provider-specific shape difference", () => {
    const exported = formatCycleAsJson("cycle-1", [perplexityRecord()]);

    expect(exported.interaction_records[0]).toEqual(perplexityRecord());
  });

  it("renders in Markdown export identically in shape to any other provider's record", () => {
    const record = perplexityRecord();
    const exported = formatCycleAsMarkdown("cycle-1", [record]);

    expect(exported).toContain(record.id);
    expect(exported).toContain(record.request.provider_id);
    expect(exported).toContain(record.request.model_id);
    expect(exported).toContain(record.request.input);
    expect(exported).toContain(record.result!.output);
  });
});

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

  it("re-orders an out-of-sequence input array by sequence, not caller order (AC1)", () => {
    const records = fixtureCycle();
    const shuffled = [records[2], records[0], records[1]];

    const exported = formatCycleAsJson("cycle-1", shuffled);

    expect(exported.interaction_records.map((record) => record.sequence)).toEqual([1, 2, 3]);
  });
});

describe("formatRecordAsMarkdown with an unknown cost (AC16)", () => {
  it("includes token/duration lines and an explicit unknown marker, never an omitted or blank cost line", () => {
    const record: InteractionRecord = {
      id: "rec-unknown-cost",
      cycle_id: "cycle-1",
      sequence: 1,
      request: {
        input: "Hello",
        provider_id: "openai",
        model_id: "some-unpriced-model",
        parameters: {},
        history: [],
      },
      result: {
        output: "Hi",
        status: "completed",
        metrics: {
          input_tokens: 12,
          output_tokens: 9,
          duration: 0.6,
          cost: null,
          requested_model_id: "some-unpriced-model",
          reported_model_id: null,
        },
      },
      created_at: "2026-12-01T14:01:10.000Z",
    };

    const exported = formatRecordAsMarkdown(record);

    expect(exported).toContain("Input tokens: 12");
    expect(exported).toContain("Output tokens: 9");
    expect(exported).toContain("Duration: 0.6 s");
    expect(exported).toContain("Cost: unknown");
    expect(exported).not.toContain("undefined");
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

  it("widens the parameters code fence when a parameter value contains backticks", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    const fenceLines = exported.split("\n").filter((line) => /^`{3,}json$/.test(line));
    const widenedFence = fenceLines.find((line) => line.length - "json".length > 3);
    expect(widenedFence).toBeDefined();
    expect(exported).toContain("```escape attempt```");
  });

  it("preserves embedded backticks in the Input text verbatim, independent of fence-widening", () => {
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

  it("re-orders an out-of-sequence input array by sequence (AC1)", () => {
    const records = fixtureCycle();
    const shuffled = [records[2], records[0], records[1]];

    const exported = formatCycleAsMarkdown("cycle-1", shuffled);

    expect(exported.indexOf("rec-1")).toBeLessThan(exported.indexOf("rec-2"));
    expect(exported.indexOf("rec-2")).toBeLessThan(exported.indexOf("rec-3"));
  });

  it("labels a later interaction's empty history distinctly from the cycle's actual first interaction", () => {
    const records = fixtureCycle();
    const exported = formatCycleAsMarkdown("cycle-1", records);

    expect(exported).toContain("_None — this is the first interaction of its AI Usage Cycle._");
    expect(exported).toContain("_None — no prior-turn history was recorded for this interaction._");
  });
});
