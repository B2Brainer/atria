// Registers the seven IPC channels the preload bridge forwards to, each a
// thin pass-through to the BackendClient — the main process never interprets
// or logs the payload content itself (no credential material is read here).
import { ipcMain } from "electron";

import type { BackendClient } from "./backend";
import { CHANNELS } from "../shared/channels";

export function registerIpcHandlers(backend: BackendClient): void {
  ipcMain.handle(CHANNELS.initiate, (_event, request: unknown, cycleId: string) =>
    backend.call("initiate", { request, cycle_id: cycleId }),
  );
  ipcMain.handle(CHANNELS.get, (_event, recordId: string) =>
    backend.call("get", { record_id: recordId }),
  );
  ipcMain.handle(CHANNELS.listByCycle, (_event, cycleId: string) =>
    backend.call("list_by_cycle", { cycle_id: cycleId }),
  );
  ipcMain.handle(CHANNELS.listCycles, () => backend.call("list_cycles"));
  ipcMain.handle(CHANNELS.getCycleSummary, (_event, cycleId: string) =>
    backend.call("get_cycle_summary", { cycle_id: cycleId }),
  );
  ipcMain.handle(CHANNELS.deleteCycle, (_event, cycleId: string) =>
    backend.call("delete_cycle", { cycle_id: cycleId }),
  );
  ipcMain.handle(CHANNELS.listModels, () => backend.call("list_models"));
  ipcMain.handle(CHANNELS.setCredential, (_event, providerId: string, secret: string) =>
    backend.call("set_credential", { provider_id: providerId, secret }),
  );
  ipcMain.handle(CHANNELS.getCredentialStatus, (_event, providerId: string) =>
    backend.call("get_credential_status", { provider_id: providerId }),
  );
  ipcMain.handle(CHANNELS.removeCredential, (_event, providerId: string) =>
    backend.call("remove_credential", { provider_id: providerId }),
  );
}
