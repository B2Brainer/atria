import { useEffect, useState } from "react";

import { atria } from "../api";
import MessageContent from "../components/MessageContent";
import ModelSelector from "../components/ModelSelector";
import { IconChevronDown, IconGear, IconPanel, IconPlus, IconSend } from "../components/icons";
import { downloadBlob, formatCycleAsJson, formatCycleAsMarkdown } from "../lib/export";
import type { InteractionRecord, ModelDescriptor } from "../../../shared/types";

interface Props {
  cycles: string[];
  activeCycleId: string;
  records: InteractionRecord[];
  models: ModelDescriptor[];
  onNewInteraction(): void;
  onSelectCycle(cycleId: string): void;
  onOpenSettings(): void;
  onSubmit(input: string, providerId: string, modelId: string): Promise<void>;
  onViewDetails(recordId: string): void;
}

interface HistoryEntry {
  cycleId: string;
  title: string;
  mostRecentAt: Date;
}

type HistoryGroup = "Today" | "Yesterday" | "Previous 7 Days" | "Older";

function groupLabel(date: Date): HistoryGroup {
  const now = new Date();
  const startOfDay = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const diffDays = Math.round((startOfDay(now) - startOfDay(date)) / 86_400_000);
  if (diffDays <= 0) return "Today";
  if (diffDays === 1) return "Yesterday";
  if (diffDays <= 7) return "Previous 7 Days";
  // A cycle older than 7 days was previously mislabeled "Previous 7 Days" —
  // every entry older than yesterday landed there regardless of actual age.
  return "Older";
}

export default function ChatWorkspace({
  cycles,
  activeCycleId,
  records,
  models,
  onNewInteraction,
  onSelectCycle,
  onOpenSettings,
  onSubmit,
  onViewDetails,
}: Props) {
  const [history, setHistory] = useState<Record<string, HistoryEntry>>({});
  const [input, setInput] = useState("");
  const [providerId, setProviderId] = useState("");
  const [modelId, setModelId] = useState("");
  const [sending, setSending] = useState(false);
  const [exportMenuCycleId, setExportMenuCycleId] = useState<string | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  // Retrieves the cycle's full, currently persisted record set at export
  // time (not whatever subset is already held in `history`/`records` state)
  // and reuses the shared Blob/anchor download mechanism. A retrieval
  // failure closes the popover without downloading, rather than throwing.
  const exportCycle = async (cycleId: string, format: "json" | "markdown") => {
    setExportMenuCycleId(null);
    let cycleRecords: InteractionRecord[];
    try {
      cycleRecords = await atria.listByCycle(cycleId);
    } catch (error) {
      // Keep the diagnostic non-sensitive (cycle id + error only, never
      // record content) — this is the only signal available for a failed
      // export, since the UI has no toast/banner mechanism to surface one.
      console.error(`Failed to export AI Usage Cycle ${cycleId}:`, error);
      return;
    }
    if (format === "json") {
      downloadBlob(
        JSON.stringify(formatCycleAsJson(cycleId, cycleRecords), null, 2),
        "application/json",
        `${cycleId}.json`,
      );
    } else {
      downloadBlob(formatCycleAsMarkdown(cycleId, cycleRecords), "text/markdown", `${cycleId}.md`);
    }
  };

  useEffect(() => {
    // Initialize the selection from the catalog's first entry once it has
    // loaded; a later selector choice is never overwritten by this effect
    // (it only fills in an as-yet-unset selection).
    if (!modelId && models.length > 0) {
      setProviderId(models[0].provider_id);
      setModelId(models[0].model_id);
    }
  }, [models, modelId]);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      for (const cycleId of cycles) {
        if (history[cycleId]) continue;
        const cycleRecords = await atria.listByCycle(cycleId);
        if (cancelled || cycleRecords.length === 0) continue;
        const first = cycleRecords[0];
        setHistory((prev) => ({
          ...prev,
          [cycleId]: {
            cycleId,
            title: first.request.input.slice(0, 48),
            mostRecentAt: new Date(cycleRecords[cycleRecords.length - 1].created_at),
          },
        }));
      }
    })();
    return () => {
      cancelled = true;
    };
    // history is intentionally omitted from the dependency list: this effect
    // only needs to fill in entries missing from it, not re-run when it changes.
  }, [cycles]);

  const grouped: Record<HistoryGroup, HistoryEntry[]> = {
    Today: [],
    Yesterday: [],
    "Previous 7 Days": [],
    Older: [],
  };
  for (const cycleId of cycles) {
    const entry = history[cycleId];
    if (!entry) continue;
    grouped[groupLabel(entry.mostRecentAt)].push(entry);
  }

  const modelLabel = (providerIdOfRecord: string, modelIdOfRecord: string): string => {
    const match = models.find(
      (model) => model.provider_id === providerIdOfRecord && model.model_id === modelIdOfRecord,
    );
    return match ? match.display_name : modelIdOfRecord;
  };

  const handleSend = async () => {
    if (!input.trim() || sending || !modelId) return;
    setSending(true);
    const toSend = input;
    setInput("");
    await onSubmit(toSend, providerId, modelId);
    setSending(false);
  };

  // tsconfig's lib target (ES2022) predates Array.prototype.findLast, so this
  // walks backwards manually rather than allocating a reversed copy per render.
  let latestRecordWithResult: InteractionRecord | undefined;
  for (let i = records.length - 1; i >= 0; i--) {
    if (records[i].result) {
      latestRecordWithResult = records[i];
      break;
    }
  }

  return (
    <>
      <aside
        className={`sidebar${sidebarCollapsed ? " collapsed" : ""}`}
        aria-hidden={sidebarCollapsed}
        inert={sidebarCollapsed}
      >
        <h1>Atria</h1>
        <button className="new-interaction-button btn btn-primary" onClick={onNewInteraction} type="button">
          <IconPlus />
          New interaction
        </button>
        {(["Today", "Yesterday", "Previous 7 Days", "Older"] as const).map((label) =>
          grouped[label].length > 0 ? (
            <div key={label}>
              <div className="history-group-label">{label.toUpperCase()}</div>
              {grouped[label].map((entry) => (
                <div
                  key={entry.cycleId}
                  className={`history-entry${entry.cycleId === activeCycleId ? " active" : ""}`}
                  onClick={() => onSelectCycle(entry.cycleId)}
                >
                  <span className="history-entry-title">{entry.title || entry.cycleId}</span>
                  <div
                    className="export-selector history-export-selector"
                    onClick={(event) => event.stopPropagation()}
                    onKeyDown={(event) => {
                      if (event.key === "Escape") setExportMenuCycleId(null);
                    }}
                  >
                    <button
                      type="button"
                      className="export-selector-trigger history-export-trigger"
                      aria-label={`Export ${entry.title || entry.cycleId}`}
                      onClick={() =>
                        setExportMenuCycleId((current) => (current === entry.cycleId ? null : entry.cycleId))
                      }
                    >
                      <IconChevronDown />
                    </button>
                    {exportMenuCycleId === entry.cycleId && (
                      <div className="export-selector-popover" role="listbox" aria-label="Export format">
                        <div
                          role="option"
                          aria-selected={false}
                          tabIndex={0}
                          className="export-selector-row"
                          onClick={() => void exportCycle(entry.cycleId, "json")}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              void exportCycle(entry.cycleId, "json");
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
                          onClick={() => void exportCycle(entry.cycleId, "markdown")}
                          onKeyDown={(event) => {
                            if (event.key === "Enter" || event.key === " ") {
                              event.preventDefault();
                              void exportCycle(entry.cycleId, "markdown");
                            }
                          }}
                        >
                          Markdown
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          ) : null,
        )}
        <div className="settings-link" onClick={onOpenSettings}>
          <IconGear /> Settings
        </div>
      </aside>
      <main className="main-panel">
        <div className="workspace-header">
          <div className="workspace-header-start">
            <button
              type="button"
              className="sidebar-toggle-button"
              aria-label={sidebarCollapsed ? "Show sidebar" : "Hide sidebar"}
              onClick={() => setSidebarCollapsed((value) => !value)}
            >
              <IconPanel />
            </button>
            <ModelSelector
              models={models}
              providerId={providerId}
              modelId={modelId}
              onSelect={(nextProviderId, nextModelId) => {
                setProviderId(nextProviderId);
                setModelId(nextModelId);
              }}
            />
          </div>
          {latestRecordWithResult && (
            <button
              type="button"
              className="cycle-details-button btn"
              onClick={() => onViewDetails(latestRecordWithResult.id)}
            >
              Cycle details
            </button>
          )}
        </div>
        <div className="thread">
          <div className="conversation-container">
            {records.map((record) => (
              <div className="exchange" key={record.id}>
                <div className="user-bubble">
                  <MessageContent content={record.request.input} />
                </div>
                {record.result && (
                  <div className="assistant-response">
                    <div className="assistant-response-model">
                      {modelLabel(record.request.provider_id, record.request.model_id)}
                    </div>
                    <MessageContent content={record.result.output} />
                    {record.result.metrics && (
                      <>
                        <span className="metric-chip">{record.result.metrics.duration.toFixed(2)} s</span>
                        <span className="metric-chip">
                          {record.result.metrics.input_tokens + record.result.metrics.output_tokens}{" "}
                          tokens
                        </span>
                      </>
                    )}
                    <span
                      className="view-details-link"
                      role="button"
                      tabIndex={0}
                      onClick={() => onViewDetails(record.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onViewDetails(record.id);
                        }
                      }}
                    >
                      Interaction details
                    </span>
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>
        <div className="composer">
          <div className="composer-card">
            <textarea
              rows={2}
              placeholder="Message Atria..."
              value={input}
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void handleSend();
                }
              }}
            />
            <div className="composer-footer">
              <div className="composer-indicator-group">
                <span
                  className={`interaction-type-badge ${
                    records.length === 0
                      ? "interaction-type-badge--clean"
                      : "interaction-type-badge--unclean"
                  }`}
                >
                  {records.length === 0 ? "Clean interaction" : "Unclean interaction"}
                </span>
                <span className="composer-hint">Enter to send · Shift+Enter for new line</span>
              </div>
              <button
                type="button"
                className="composer-send-button"
                aria-label="Send"
                disabled={!input.trim() || sending || !modelId}
                onClick={() => void handleSend()}
              >
                <IconSend />
              </button>
            </div>
          </div>
        </div>
      </main>
    </>
  );
}
