import { useEffect, useState } from "react";

import { atria } from "../api";
import MessageContent from "../components/MessageContent";
import ModelSelector from "../components/ModelSelector";
import { IconGear, IconPanel, IconPlus, IconSend } from "../components/icons";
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
  onViewDetails(record: InteractionRecord): void;
  onViewCycleDetails(cycleId: string): void;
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
  onViewCycleDetails,
}: Props) {
  const [history, setHistory] = useState<Record<string, HistoryEntry>>({});
  const [input, setInput] = useState("");
  const [providerId, setProviderId] = useState("");
  const [modelId, setModelId] = useState("");
  const [sending, setSending] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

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
          {records.length > 0 && (
            <button
              type="button"
              className="cycle-details-button btn"
              onClick={() => onViewCycleDetails(activeCycleId)}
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
                    {record.result.metrics?.duration != null && (
                      <span className="metric-chip">{record.result.metrics.duration.toFixed(2)} s</span>
                    )}
                    {record.result.metrics?.input_tokens != null &&
                      record.result.metrics.output_tokens != null && (
                        <span className="metric-chip">
                          {record.result.metrics.input_tokens + record.result.metrics.output_tokens}{" "}
                          tokens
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
