// Shared IPC-boundary types — the renderer-visible shape of the seven JSON-RPC
// operations `api/` exposes (Increment 5, Design References: data/code.md).
// Mirrors core/interaction/models.py and core/records/models.py field-for-field;
// no field is added here beyond what those models already establish.

export interface CostInfo {
  amount: string;
  currency: string;
  source: string;
  input_price_per_million: string | null;
  output_price_per_million: string | null;
}

export interface ExecutionMetrics {
  input_tokens: number | null;
  output_tokens: number | null;
  duration: number | null;
  cost: CostInfo | null;
  requested_model_id: string | null;
  reported_model_id: string | null;
}

export interface InteractionResult {
  output: string;
  status: string;
  metrics: ExecutionMetrics | null;
}

export interface InteractionTurn {
  input: string;
  output: string;
}

export interface InteractionRequest {
  input: string;
  provider_id: string;
  model_id: string;
  parameters: Record<string, unknown>;
  history: InteractionTurn[];
}

export interface InteractionRecord {
  id: string;
  cycle_id: string;
  sequence: number;
  request: InteractionRequest;
  result: InteractionResult | null;
  created_at: string;
}

export interface CycleSummary {
  cycle_id: string;
  models_used: string[];
  status: "completed" | "in_progress" | "error";
  started_at: string;
  last_activity_at: string;
  total_duration: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_cost: string;
  interaction_count: number;
  interactions_with_unknown_cost: number;
}

export interface ModelDescriptor {
  provider_id: string;
  model_id: string;
  display_name: string;
  context_window: number | null;
}

export type CredentialStatusValue = "configured" | "invalid" | "not_configured";

export interface CredentialStatus {
  configured: boolean;
  status: CredentialStatusValue;
  masked_preview: string | null;
}

export interface SuccessOutcome {
  success: boolean;
}

// The bridge preload exposes on window.atria — the renderer's only way to
// reach the backend (Increment 5 Expected Behavior item 11: renderer isolation).
export interface AtriaBridge {
  initiate(request: InteractionRequest, cycleId: string): Promise<InteractionRecord>;
  get(recordId: string): Promise<InteractionRecord>;
  listByCycle(cycleId: string): Promise<InteractionRecord[]>;
  listCycles(): Promise<string[]>;
  getCycleSummary(cycleId: string): Promise<CycleSummary>;
  deleteCycle(cycleId: string): Promise<SuccessOutcome>;
  listModels(): Promise<ModelDescriptor[]>;
  setCredential(providerId: string, secret: string): Promise<SuccessOutcome>;
  getCredentialStatus(providerId: string): Promise<CredentialStatus>;
  removeCredential(providerId: string): Promise<SuccessOutcome>;
}

declare global {
  interface Window {
    atria: AtriaBridge;
  }
}
