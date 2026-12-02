import { useState } from "react";

import { IconChevronDown, IconClose } from "./icons";
import MessageContent from "./MessageContent";
import { downloadBlob, formatRecordAsMarkdown } from "../lib/export";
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
        <button type="button" className="btn" onClick={onClose} aria-label="Close">
          <IconClose />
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
          <div className="stat-tile-grid">
            <div className="stat-tile">
              <div className="stat-tile-label">Duration</div>
              <div className="stat-tile-value">{record.result.metrics.duration.toFixed(2)} s</div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Input tokens</div>
              <div className="stat-tile-value">{record.result.metrics.input_tokens}</div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Output tokens</div>
              <div className="stat-tile-value">{record.result.metrics.output_tokens}</div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Cost</div>
              <div className="stat-tile-value">{record.result.metrics.cost}</div>
            </div>
          </div>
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
        <button
          type="button"
          className="btn"
          onClick={() => navigator.clipboard.writeText(JSON.stringify(record))}
        >
          Copy record
        </button>
        <div
          className="export-selector"
          onKeyDown={(event) => {
            if (event.key === "Escape") setExportMenuOpen(false);
          }}
        >
          <button
            type="button"
            className="export-selector-trigger btn"
            onClick={() => setExportMenuOpen((value) => !value)}
          >
            Export
            <IconChevronDown />
          </button>
          {exportMenuOpen && (
            <div className="export-selector-popover" role="listbox" aria-label="Export format">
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
  downloadBlob(JSON.stringify(record, null, 2), "application/json", `${record.id}.json`);
}

function exportAsMarkdownFile(record: InteractionRecord): void {
  downloadBlob(formatRecordAsMarkdown(record), "text/markdown", `${record.id}.md`);
}
