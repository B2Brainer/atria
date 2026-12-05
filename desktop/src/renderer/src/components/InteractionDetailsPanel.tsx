import { IconClose } from "./icons";
import MessageContent from "./MessageContent";
import { downloadBlob, formatRecordAsMarkdown } from "../lib/export";
import type { InteractionRecord } from "../../../shared/types";

interface Props {
  record: InteractionRecord;
  /** Derived, caller-computed classification of `record`'s position within
      its own cycle (Increment 14 Open Decisions 4) — not stored or
      re-derived here. */
  interactionType: "clean" | "unclean";
  onClose(): void;
}

export default function InteractionDetailsPanel({ record, interactionType, onClose }: Props) {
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
        <div className="detail-row">
          <span className="detail-row-label">Provider</span>
          <span className="detail-row-value">{record.request.provider_id}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Model</span>
          <span className="detail-row-value">{record.request.model_id}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Type</span>
          <span className="detail-row-value">
            {interactionType === "clean" ? "Clean interaction" : "Unclean interaction"}
          </span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Status</span>
          <span className="detail-row-value">{record.result?.status ?? "pending"}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Created</span>
          <span className="detail-row-value">{record.created_at}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">ID</span>
          <span className="detail-row-value">{record.id}</span>
        </div>
      </section>

      {record.result?.metrics && (
        <section>
          <h3>Metrics</h3>
          <div className="stat-tile-grid">
            <div className="stat-tile">
              <div className="stat-tile-label">Time</div>
              <div className="stat-tile-value">
                {record.result.metrics.duration != null
                  ? `${record.result.metrics.duration.toFixed(2)} s`
                  : "Unknown"}
              </div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Input</div>
              <div className="stat-tile-value">{record.result.metrics.input_tokens ?? "Unknown"}</div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Output</div>
              <div className="stat-tile-value">{record.result.metrics.output_tokens ?? "Unknown"}</div>
            </div>
            <div className="stat-tile">
              <div className="stat-tile-label">Cost</div>
              <div className="stat-tile-value">
                {record.result.metrics.cost ? record.result.metrics.cost.amount : "Cost unknown"}
              </div>
            </div>
          </div>
        </section>
      )}

      <section>
        <h3>Input</h3>
        <div className="details-panel-content-box">
          <MessageContent content={record.request.input} />
        </div>
      </section>

      {record.result && (
        <section>
          <h3>Output</h3>
          <div className="details-panel-content-box">
            <MessageContent content={record.result.output} />
          </div>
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

      <div className="details-panel-actions">
        <button type="button" className="btn" onClick={() => exportAsMarkdownFile(record)}>
          Export .md
        </button>
        <button type="button" className="btn" onClick={() => exportAsJsonFile(record)}>
          Export .json
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => navigator.clipboard.writeText(JSON.stringify(record))}
        >
          Copy record
        </button>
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
