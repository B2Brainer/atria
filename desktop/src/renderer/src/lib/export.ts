// Shared export utilities for Interaction Records and AI Usage Cycles.
// `downloadBlob` and `codeFence` were extracted unchanged from
// InteractionDetailsPanel.tsx (Expansion 03); `formatRecordAsMarkdown` was
// extracted with one behavior change (the empty-history wording now
// distinguishes a cycle's actual first interaction from a later interaction
// with no prior turns — see its own comment) so ChatWorkspace's cycle-level
// export can reuse these helpers without duplicating the single-record
// fidelity guarantees (verbatim input/output, fence-widening against
// embedded backticks).
import type { InteractionRecord } from "../../../shared/types";

export function downloadBlob(content: string, type: string, filename: string): void {
  const blob = new Blob([content], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

// A fence of backticks must be longer than any backtick run already present
// in the fenced content, or the content breaks out of the code block early.
export function codeFence(content: string): string {
  const longestRun = (content.match(/`+/g) ?? []).reduce((max, run) => Math.max(max, run.length), 2);
  return "`".repeat(longestRun + 1);
}

// `result.output`/`request.input` are inserted verbatim (no escaping or
// Markdown-AST round-trip) so any code block or math expression they already
// contain survives byte-for-byte, matching the JSON export's unmodified-data
// guarantee (increment-F AC7). `headingLevel` lets a cycle export nest each
// record's section one level deeper; the default (1) reproduces the
// single-record export's prior heading structure. The empty-history wording
// below keys off `record.sequence === 1` (InteractionRecordManagement always
// assigns sequence starting at 1 per cycle, core/records/operations.py's
// `_assign_sequence`) to tell a cycle's actual first interaction apart from a
// later interaction that merely has no prior-turn history — this changed the
// single-record export's wording for a non-first record with empty history
// (the old text unconditionally called every such record "the first
// interaction," which was already incorrect before this change; no existing
// test asserted that literal string).
export function formatRecordAsMarkdown(record: InteractionRecord, headingLevel = 1): string {
  const h = "#".repeat(headingLevel);
  const h2 = "#".repeat(headingLevel + 1);
  const lines: string[] = [];

  lines.push(`${h} Interaction Record`, "");
  lines.push(`- **ID:** ${record.id}`);
  lines.push(`- **AI Usage Cycle:** ${record.cycle_id}`);
  lines.push(`- **Sequence:** ${record.sequence}`);
  lines.push(`- **Created at:** ${record.created_at}`);
  lines.push(`- **Provider / Model:** ${record.request.provider_id} / ${record.request.model_id}`);
  lines.push(`- **Status:** ${record.result?.status ?? "pending"}`);
  lines.push("");

  if (record.result?.metrics) {
    const metrics = record.result.metrics;
    lines.push(`${h2} Metrics`, "");
    lines.push(`- Input tokens: ${metrics.input_tokens ?? "unknown"}`);
    lines.push(`- Output tokens: ${metrics.output_tokens ?? "unknown"}`);
    lines.push(`- Duration: ${metrics.duration != null ? `${metrics.duration} s` : "unknown"}`);
    lines.push(`- Cost: ${metrics.cost ? metrics.cost.amount : "unknown"}`);
    lines.push("");
  }

  const parametersJson = JSON.stringify(record.request.parameters, null, 2);
  const fence = codeFence(parametersJson);
  lines.push(`${h2} Parameters`, "");
  lines.push(`${fence}json`);
  lines.push(parametersJson);
  lines.push(fence, "");

  lines.push(`${h2} Prior context`, "");
  if (record.request.history.length === 0) {
    lines.push(
      record.sequence === 1
        ? "_None — this is the first interaction of its AI Usage Cycle._"
        : "_None — no prior-turn history was recorded for this interaction._",
      "",
    );
  } else {
    record.request.history.forEach((turn, index) => {
      lines.push(`${index + 1}. **User:** ${turn.input}`);
      lines.push(`   **Assistant:** ${turn.output}`, "");
    });
  }

  lines.push(`${h2} Input`, "");
  lines.push(record.request.input, "");

  if (record.result) {
    lines.push(`${h2} Output`, "");
    lines.push(record.result.output);
  }

  return lines.join("\n");
}

export interface CycleJsonExport {
  cycle_id: string;
  interaction_count: number;
  interaction_records: InteractionRecord[];
}

// `atria.listByCycle` already returns records sorted by `sequence`
// (InteractionRecordManagement._reconstruct_conversation); sorting again
// here is a defensive guarantee, not a correction of an expected input, so
// both cycle-export entry points can promise "in original sequence order"
// on their own terms rather than on a caller's.
function bySequence(records: InteractionRecord[]): InteractionRecord[] {
  return [...records].sort((a, b) => a.sequence - b.sequence);
}

export function formatCycleAsJson(cycleId: string, records: InteractionRecord[]): CycleJsonExport {
  const ordered = bySequence(records);
  return {
    cycle_id: cycleId,
    interaction_count: ordered.length,
    interaction_records: ordered,
  };
}

export function formatCycleAsMarkdown(cycleId: string, records: InteractionRecord[]): string {
  const ordered = bySequence(records);
  const lines: string[] = [];
  lines.push("# AI Usage Cycle", "");
  lines.push(`- **Cycle ID:** ${cycleId}`);
  lines.push(`- **Interactions:** ${ordered.length}`);
  lines.push("");

  ordered.forEach((record) => {
    lines.push(formatRecordAsMarkdown(record, 2));
    lines.push("");
  });

  return lines.join("\n");
}
