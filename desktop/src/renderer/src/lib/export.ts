// Shared export utilities for Interaction Records and AI Usage Cycles.
// `downloadBlob`, `codeFence`, and `formatRecordAsMarkdown` were extracted
// unchanged from InteractionDetailsPanel.tsx (Expansion 03) so ChatWorkspace's
// cycle-level export can reuse them without duplicating the single-record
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
// record's section one level deeper; the default (1) preserves the original
// single-record output exactly.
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
    lines.push(`- Input tokens: ${metrics.input_tokens}`);
    lines.push(`- Output tokens: ${metrics.output_tokens}`);
    lines.push(`- Duration: ${metrics.duration} s`);
    lines.push(`- Cost: ${metrics.cost}`);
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
    lines.push("_None — this is the first interaction of its AI Usage Cycle._", "");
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

// `records` is expected already sorted by sequence (as `atria.listByCycle`
// already returns it) — no re-sorting or reconstruction happens here.
export function formatCycleAsJson(cycleId: string, records: InteractionRecord[]): CycleJsonExport {
  return {
    cycle_id: cycleId,
    interaction_count: records.length,
    interaction_records: records,
  };
}

export function formatCycleAsMarkdown(cycleId: string, records: InteractionRecord[]): string {
  const lines: string[] = [];
  lines.push("# AI Usage Cycle", "");
  lines.push(`- **Cycle ID:** ${cycleId}`);
  lines.push(`- **Interactions:** ${records.length}`);
  lines.push("");

  records.forEach((record) => {
    lines.push(formatRecordAsMarkdown(record, 2));
    lines.push("");
  });

  return lines.join("\n");
}
