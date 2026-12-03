export type StageName = "tls" | "origin" | "rate" | "token" | "scope" | "tool";
export type StageDecision = "allow" | "deny" | "skipped";

export interface GateStage {
  name: StageName;
  decision: StageDecision;
  code: string | null;
  http_status: number | null;
  reason: string;
}

export interface GateTrace {
  outcome: "allow" | "deny";
  denied_at: StageName | null;
  stages: GateStage[];
  policy_version: string;
}

export interface Scenario {
  id: string;
  label: string;
  summary: string;
  token_scenario: string;
  tool: string;
  scheme: "http" | "https";
  origin: string | null;
  host: string;
  expect: "allow" | "deny";
}

export interface Session {
  subject: string;
  tenant_id: string;
  scopes: string[];
  audience: string;
  expires_at: string;
}

export interface FixtureToken {
  scenario: string;
  token: string;
  scope: string;
  tenant_id: string | null;
  note: string;
}

export interface ToolSummary {
  name: string;
  description: string;
  required_scope: string;
  side_effect: boolean;
  idempotent: boolean;
  input_schema: { properties?: Record<string, { description?: string; type?: string }>; required?: string[] };
}

export interface Capabilities {
  server_name: string;
  server_version: string;
  protocol_version: string;
  policy_version: string;
  endpoint: string;
  audience: string;
  tools: ToolSummary[];
}

export interface TicketView {
  ticket_id: string;
  title: string;
  status: "open" | "closed";
  priority: "low" | "normal" | "high";
  body: string;
  opened_at: string;
}

export interface AuditEvent {
  id: number;
  tenant_id: string | null;
  subject_hash: string;
  request_id: string;
  tool: string;
  stage: StageName;
  decision: "allow" | "deny";
  code: string | null;
  policy_version: string;
  created_at: string;
}

export interface ControlView {
  control: string;
  stage: string;
  file: string;
  summary: string;
}

export interface TaxonomyEntry {
  category: string;
  retryable: boolean;
  http_status: number;
  meaning: string;
}

export interface ApiError {
  error: { code: string; message: string };
  request_id: string;
}

export interface JsonRpcResponse {
  jsonrpc: "2.0";
  id: number | null;
  result?: unknown;
  error?: { code: number; message: string };
}

export interface ToolResult {
  content: { type: string; text?: string }[];
  structuredContent?: Record<string, unknown>;
  isError?: boolean;
}

export interface Exchange {
  id: number;
  method: string;
  httpStatus: number;
  milliseconds: number;
  request: unknown;
  response: unknown;
  at: string;
}
