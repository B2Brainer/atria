import { useEffect, useState } from "react";

import { IconClose } from "./icons";
import { atria } from "../api";
import { downloadBlob, formatCycleAsJson, formatCycleAsMarkdown } from "../lib/export";
import type { CycleSummary, InteractionRecord, ModelDescriptor } from "../../../shared/types";

interface Props {
  cycleId: string;
  models: ModelDescriptor[];
  onClose(): void;
  onViewDetails(record: InteractionRecord): void;
  /** Invoked after a successful delete, so the caller can close this panel
      and refresh the sidebar's cycle list (Expected Behavior item 10). */
  onDeleted(cycleId: string): void;
}

const STATUS_LABEL: Record<CycleSummary["status"], string> = {
  completed: "Completed",
  in_progress: "In progress",
  error: "Error",
};

export default function CycleDetailsPanel({ cycleId, models, onClose, onViewDetails, onDeleted }: Props) {
  const [summary, setSummary] = useState<CycleSummary | null>(null);
  const [records, setRecords] = useState<InteractionRecord[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    // Fetched independently of App.tsx's `records` state (which tracks only
    // the active cycle), so Cycle Details works for a non-active sidebar
    // cycle too (Expected Behavior item 8). No live-subscription: a reopen
    // is the only supported refresh path.
    let cancelled = false;
    setSummary(null);
    setRecords([]);
    setError(null);
    (async () => {
      try {
        const [fetchedSummary, fetchedRecords] = await Promise.all([
          atria.getCycleSummary(cycleId),
          atria.listByCycle(cycleId),
        ]);
        if (cancelled) return;
        setSummary(fetchedSummary);
        setRecords(fetchedRecords);
      } catch (err) {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : String(err));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [cycleId]);

  const modelLabel = (providerId: string, modelId: string): string => {
    const match = models.find(
      (model) => model.provider_id === providerId && model.model_id === modelId,
    );
    return match ? match.display_name : modelId;
  };

  const handleDelete = async () => {
    if (!window.confirm("Delete this cycle? This cannot be undone.")) return;
    try {
      await atria.deleteCycle(cycleId);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return;
    }
    onDeleted(cycleId);
  };

  if (error) {
    return (
      <aside className="details-panel">
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <h2>Cycle details</h2>
          <button type="button" className="btn" onClick={onClose} aria-label="Close">
            <IconClose />
          </button>
        </div>
        <div className="error-banner">{error}</div>
      </aside>
    );
  }

  if (!summary) {
    return (
      <aside className="details-panel">
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <h2>Cycle details</h2>
          <button type="button" className="btn" onClick={onClose} aria-label="Close">
            <IconClose />
          </button>
        </div>
      </aside>
    );
  }

  const name = records[0]?.request.input.slice(0, 48) ?? cycleId;

  return (
    <aside className="details-panel">
      <div style={{ display: "flex", justifyContent: "space-between" }}>
        <h2>Cycle details</h2>
        <button type="button" className="btn" onClick={onClose} aria-label="Close">
          <IconClose />
        </button>
      </div>

      <section>
        <h3>Overview</h3>
        <div className="detail-row">
          <span className="detail-row-label">Name</span>
          <span className="detail-row-value">{name}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Models used</span>
          <span className="detail-row-value">
            {summary.models_used
              .map((modelId) => {
                const record = records.find((r) => r.request.model_id === modelId);
                return record ? modelLabel(record.request.provider_id, modelId) : modelId;
              })
              .join(", ")}
          </span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Status</span>
          <span className={`cycle-status-badge cycle-status-badge--${summary.status}`}>
            {STATUS_LABEL[summary.status]}
          </span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Started</span>
          <span className="detail-row-value">{summary.started_at}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Last activity</span>
          <span className="detail-row-value">{summary.last_activity_at}</span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">ID</span>
          <span className="detail-row-value">{summary.cycle_id}</span>
        </div>
      </section>

      <section>
        <h3>Cycle metrics</h3>
        <div className="stat-tile-grid">
          <div className="stat-tile">
            <div className="stat-tile-label">Total time</div>
            <div className="stat-tile-value">{summary.total_duration.toFixed(2)} s</div>
          </div>
          <div className="stat-tile">
            <div className="stat-tile-label">Input</div>
            <div className="stat-tile-value">{summary.total_input_tokens}</div>
          </div>
          <div className="stat-tile">
            <div className="stat-tile-label">Output</div>
            <div className="stat-tile-value">{summary.total_output_tokens}</div>
          </div>
          <div className="stat-tile">
            <div className="stat-tile-label">Total cost</div>
            <div className="stat-tile-value">{summary.total_cost}</div>
          </div>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Total tokens</span>
          <span className="detail-row-value">
            {summary.total_input_tokens + summary.total_output_tokens}
          </span>
        </div>
        <div className="detail-row">
          <span className="detail-row-label">Interactions</span>
          <span className="detail-row-value">{summary.interaction_count}</span>
        </div>
        {summary.interactions_with_unknown_cost > 0 && (
          <div className="detail-row">
            <span className="detail-row-label">Unknown cost</span>
            <span className="detail-row-value">
              {summary.interactions_with_unknown_cost} interaction
              {summary.interactions_with_unknown_cost === 1 ? "" : "s"} — total cost is partial
            </span>
          </div>
        )}
      </section>

      <section>
        <h3>Interactions</h3>
        <div className="cycle-interactions-list">
          {records.map((record, index) => (
            <div className="cycle-interaction-row" key={record.id}>
              <div className="cycle-interaction-row-header">
                <span className="cycle-interaction-row-number">#{index + 1}</span>
                <span className="cycle-interaction-row-timestamp">{record.created_at}</span>
                <span className="cycle-interaction-row-model">
                  {modelLabel(record.request.provider_id, record.request.model_id)}
                </span>
              </div>
              <div className="cycle-interaction-row-input">{record.request.input.slice(0, 60)}</div>
              {record.result?.metrics?.duration != null && (
                <span className="metric-chip">{record.result.metrics.duration.toFixed(2)} s</span>
              )}
              {record.result?.metrics?.input_tokens != null &&
                record.result.metrics.output_tokens != null && (
                  <span className="metric-chip">
                    {record.result.metrics.input_tokens + record.result.metrics.output_tokens} tokens
                  </span>
                )}
              <span
                className="view-details-link"
                role="button"
                tabIndex={0}
                onClick={() => onViewDetails(record)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onViewDetails(record);
                  }
                }}
              >
                View details
              </span>
            </div>
          ))}
        </div>
      </section>

      <div className="details-panel-actions">
        <button
          type="button"
          className="btn"
          onClick={() =>
            downloadBlob(formatCycleAsMarkdown(cycleId, records), "text/markdown", `${cycleId}.md`)
          }
        >
          Export .md
        </button>
        <button
          type="button"
          className="btn"
          onClick={() =>
            downloadBlob(
              JSON.stringify(formatCycleAsJson(cycleId, records), null, 2),
              "application/json",
              `${cycleId}.json`,
            )
          }
        >
          Export .json
        </button>
        <button type="button" className="btn btn-danger" onClick={() => void handleDelete()}>
          Delete cycle
        </button>
      </div>
    </aside>
  );
}
