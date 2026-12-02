import { useState } from "react";

import MessageContent from "./MessageContent";
import type { InteractionRecord } from "../../../shared/types";

interface Props {
  record: InteractionRecord;
  onClose(): void;
}

export default function InteractionDetailsPanel({ record, onClose }: Props) {
  const [exportMenuOpen, setExportMenuOpen] = useState(false);

  return (
    <aside className="details-panel">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <h2>Interaction details</h2>
        <button type="button" onClick={onClose} aria-label="Close">
          ×
        </button>
      </div>

      <section>
        <h3>Overview</h3>
        <div>Provider: {record.request.provider_id}</div>
        <div>Model: {record.request.model_id}</div>
        <div>Status: {record.result?.status ?? "pending"}</div>
        <div>ID: {record.id}</div>
      </section>

      {record.result?.metrics && (
        <section>
          <h3>Metrics</h3>
          <div>Duration: {record.result.metrics.duration.toFixed(2)} s</div>
          <div>Input tokens: {record.result.metrics.input_tokens}</div>
          <div>Output tokens: {record.result.metrics.output_tokens}</div>
          <div>Cost: {record.result.metrics.cost}</div>
        </section>
      )}

      <section>
        <h3>Input</h3>
        <MessageContent content={record.request.input} />
      </section>

      {record.result && (
        <section>
          <h3>Output</h3>
          <MessageContent content={record.result.output} />
        </section>
      )}

      <section>
        <h3>Parameters</h3>
        <pre>{JSON.stringify(record.request.parameters, null, 2)}</pre>
        {/* A static label naming the storage mechanism, never the secret
            itself — consistent with the no-credential-material-in-IPC
            constraint (Increment 5 Expected Behavior item 10). */}
        <div>Credential: macOS Keychain</div>
      </section>

      <div style={{ display: "flex", gap: 8, marginTop: 16 }}>
        <button type="button" onClick={() => navigator.clipboard.writeText(JSON.stringify(record))}>
          Copy record
        </button>
        <div className="export-selector">
          <button
            type="button"
            className="export-selector-trigger"
            onClick={() => setExportMenuOpen((value) => !value)}
          >
            Export
            <span aria-hidden="true"> ⌄</span>
          </button>
          {exportMenuOpen && (
            <div className="export-selector-popover">
              <div
                role="option"
                aria-selected={false}
                tabIndex={0}
                className="export-selector-row"
                onClick={() => {
                  exportAsJsonFile(record);
                  setExportMenuOpen(false);
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    exportAsJsonFile(record);
                    setExportMenuOpen(false);
                  } else if (event.key === "Escape") {
                    setExportMenuOpen(false);
                  }
                }}
              >
                JSON
              </div>
              <div
                role="option"
                aria-selected={false}
                tabIndex={0}
                className="export-selector-row"
                onClick={() => {
                  exportAsMarkdownFile(record);
                  setExportMenuOpen(false);
                }}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    exportAsMarkdownFile(record);
                    setExportMenuOpen(false);
                  } else if (event.key === "Escape") {
                    setExportMenuOpen(false);
                  }
                }}
              >
                Markdown
              </div>
            </div>
          )}
        </div>
        {/* No "Delete" action: this increment exposes no record-deletion
            operation (the Scope/Resolved Decisions permit exactly one new
            core/ports/ addition, list_cycles(), and a delete capability is
            not it) — adding one here would be new core/ scope beyond what
            was approved. */}
      </div>
    </aside>
  );
}

function exportAsJsonFile(record: InteractionRecord): void {
  const blob = new Blob([JSON.stringify(record, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${record.id}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

// `result.output`/`request.input` are inserted verbatim (no escaping or
// Markdown-AST round-trip) so any code block or math expression they already
// contain survives byte-for-byte, matching the JSON export's unmodified-data
// guarantee (increment-F AC7).
function formatRecordAsMarkdown(record: InteractionRecord): string {
  const lines: string[] = [];

  lines.push("# Interaction Record", "");
  lines.push(`- **ID:** ${record.id}`);
  lines.push(`- **AI Usage Cycle:** ${record.cycle_id}`);
  lines.push(`- **Sequence:** ${record.sequence}`);
  lines.push(`- **Created at:** ${record.created_at}`);
  lines.push(`- **Provider / Model:** ${record.request.provider_id} / ${record.request.model_id}`);
  lines.push(`- **Status:** ${record.result?.status ?? "pending"}`);
  lines.push("");

  if (record.result?.metrics) {
    const metrics = record.result.metrics;
    lines.push("## Metrics", "");
    lines.push(`- Input tokens: ${metrics.input_tokens}`);
    lines.push(`- Output tokens: ${metrics.output_tokens}`);
    lines.push(`- Duration: ${metrics.duration} s`);
    lines.push(`- Cost: ${metrics.cost}`);
    lines.push("");
  }

  lines.push("## Parameters", "");
  lines.push("```json");
  lines.push(JSON.stringify(record.request.parameters, null, 2));
  lines.push("```", "");

  lines.push("## Prior context", "");
  if (record.request.history.length === 0) {
    lines.push("_None — this is the first interaction of its AI Usage Cycle._", "");
  } else {
    record.request.history.forEach((turn, index) => {
      lines.push(`${index + 1}. **User:** ${turn.input}`);
      lines.push(`   **Assistant:** ${turn.output}`, "");
    });
  }

  lines.push("## Input", "");
  lines.push(record.request.input, "");

  if (record.result) {
    lines.push("## Output", "");
    lines.push(record.result.output);
  }

  return lines.join("\n");
}

function exportAsMarkdownFile(record: InteractionRecord): void {
  const blob = new Blob([formatRecordAsMarkdown(record)], { type: "text/markdown" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${record.id}.md`;
  link.click();
  URL.revokeObjectURL(url);
}
