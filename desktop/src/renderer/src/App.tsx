import { useCallback, useEffect, useState } from "react";

import { atria } from "./api";
import CycleDetailsPanel from "./components/CycleDetailsPanel";
import InteractionDetailsPanel from "./components/InteractionDetailsPanel";
import ChatWorkspace from "./routes/ChatWorkspace";
import Settings from "./routes/Settings";
import type { InteractionRecord, ModelDescriptor } from "../../shared/types";

type Route = "chat" | "settings";

export default function App() {
  const [route, setRoute] = useState<Route>("chat");
  const [cycles, setCycles] = useState<string[]>([]);
  const [activeCycleId, setActiveCycleId] = useState<string>(() => crypto.randomUUID());
  const [records, setRecords] = useState<InteractionRecord[]>([]);
  const [models, setModels] = useState<ModelDescriptor[]>([]);
  const [detailsRecord, setDetailsRecord] = useState<InteractionRecord | null>(null);
  const [cycleDetailsId, setCycleDetailsId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshCycles = useCallback(async () => {
    try {
      setCycles(await atria.listCycles());
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  const refreshModels = useCallback(async () => {
    try {
      setModels(await atria.listModels());
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  const refreshRecords = useCallback(async (cycleId: string) => {
    try {
      setRecords(await atria.listByCycle(cycleId));
    } catch (err) {
      setError((err as Error).message);
    }
  }, []);

  useEffect(() => {
    void refreshCycles();
  }, [refreshCycles]);

  useEffect(() => {
    void refreshModels();
  }, [refreshModels]);

  useEffect(() => {
    void refreshRecords(activeCycleId);
  }, [activeCycleId, refreshRecords]);

  const handleNewInteraction = useCallback(() => {
    // The renderer assigns a fresh cycle_id locally (crypto.randomUUID()); no
    // persistence write happens until the first submitted request for it is
    // saved — this increment introduces no eighth "create cycle" operation.
    setActiveCycleId(crypto.randomUUID());
    setRecords([]);
    setRoute("chat");
  }, []);

  const handleSelectCycle = useCallback((cycleId: string) => {
    setActiveCycleId(cycleId);
    setRoute("chat");
  }, []);

  const handleSubmit = useCallback(
    async (input: string, providerId: string, modelId: string) => {
      try {
        setError(null);
        await atria.initiate(
          { input, provider_id: providerId, model_id: modelId, parameters: {}, history: [] },
          activeCycleId,
        );
        await refreshRecords(activeCycleId);
        await refreshCycles();
      } catch (err) {
        setError((err as Error).message);
      }
    },
    [activeCycleId, refreshCycles, refreshRecords],
  );

  // Mutual exclusion (Expected Behavior item 9): opening one details panel
  // always closes the other — at most one is ever rendered. The full record
  // is stored directly (not looked up by id in `records`, which only tracks
  // the active cycle) so "View details" from a non-active cycle's
  // CycleDetailsPanel resolves correctly instead of silently finding nothing.
  const handleViewDetails = useCallback((record: InteractionRecord) => {
    setCycleDetailsId(null);
    setDetailsRecord(record);
  }, []);

  const handleViewCycleDetails = useCallback((cycleId: string) => {
    setDetailsRecord(null);
    setCycleDetailsId(cycleId);
  }, []);

  // Entering Settings closes any open details panel (Settings Refinement
  // Expected Behavior 8): detailsRecord/cycleDetailsId render unconditionally
  // alongside the route ternary below, so without this they would stay
  // docked beside the Settings screen instead of closing.
  const handleOpenSettings = useCallback(() => {
    setDetailsRecord(null);
    setCycleDetailsId(null);
    setRoute("settings");
  }, []);

  const handleCycleDeleted = useCallback(
    (deletedCycleId: string) => {
      setCycleDetailsId(null);
      void refreshCycles();
      if (deletedCycleId === activeCycleId) {
        setRecords([]);
      }
    },
    [activeCycleId, refreshCycles],
  );

  return (
    <div className="app-shell">
      {error && <div className="error-banner">{error}</div>}
      {route === "chat" ? (
        <ChatWorkspace
          cycles={cycles}
          activeCycleId={activeCycleId}
          records={records}
          models={models}
          onNewInteraction={handleNewInteraction}
          onSelectCycle={handleSelectCycle}
          onOpenSettings={handleOpenSettings}
          onSubmit={handleSubmit}
          onViewDetails={handleViewDetails}
          onViewCycleDetails={handleViewCycleDetails}
        />
      ) : (
        <Settings onBackToChat={() => setRoute("chat")} />
      )}
      {detailsRecord && (
        <InteractionDetailsPanel
          record={detailsRecord}
          interactionType={detailsRecord.sequence === 1 ? "clean" : "unclean"}
          onClose={() => setDetailsRecord(null)}
        />
      )}
      {cycleDetailsId && (
        <CycleDetailsPanel
          cycleId={cycleDetailsId}
          models={models}
          onClose={() => setCycleDetailsId(null)}
          onViewDetails={handleViewDetails}
          onDeleted={handleCycleDeleted}
        />
      )}
    </div>
  );
}
