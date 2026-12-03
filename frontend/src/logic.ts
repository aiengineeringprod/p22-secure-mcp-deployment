import type { GateStage, GateTrace, Scenario, StageName } from "./types";

export const STAGE_ORDER: StageName[] = ["tls", "origin", "rate", "token", "scope", "tool"];

export const STAGE_LABELS: Record<StageName, string> = {
  tls: "TLS",
  origin: "Origin",
  rate: "Rate",
  token: "Token",
  scope: "Scope",
  tool: "Tool",
};

/** The request-path scenarios the console can run. Each one is answered by the real gate on the server. */
export const scenarios: Scenario[] = [
  { id: "writer-close", label: "Writer closes a ticket", summary: "Valid token with tickets.write, HTTPS, allowed origin.", token_scenario: "writer_valid", tool: "close_ticket", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "allow" },
  { id: "reader-search", label: "Reader searches tickets", summary: "Valid token with tickets.read calls a read tool.", token_scenario: "reader_valid", tool: "search_tickets", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "allow" },
  { id: "reader-close", label: "Reader tries to close", summary: "Valid token, but without tickets.write. Denied at scope.", token_scenario: "reader_valid", tool: "close_ticket", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
  { id: "forged", label: "Forged signature", summary: "A token signed by a key the server does not publish.", token_scenario: "forged_signature", tool: "close_ticket", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
  { id: "wrong-audience", label: "Token for another API", summary: "Correctly signed, but its audience is another resource.", token_scenario: "wrong_audience", tool: "search_tickets", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
  { id: "expired", label: "Expired token", summary: "Signed and well-formed, but past its expiry and leeway.", token_scenario: "expired", tool: "get_ticket", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
  { id: "no-token", label: "No token", summary: "The request has no Authorization header.", token_scenario: "none", tool: "search_tickets", scheme: "https", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
  { id: "cross-origin", label: "Cross-site browser request", summary: "A valid token sent from an origin that is not allowlisted.", token_scenario: "writer_valid", tool: "close_ticket", scheme: "https", origin: "https://evil.example", host: "127.0.0.1:5222", expect: "deny" },
  { id: "rebinding", label: "DNS rebinding Host", summary: "The Host header names a hostname outside the allowlist.", token_scenario: "writer_valid", tool: "search_tickets", scheme: "https", origin: null, host: "attacker.example:5222", expect: "deny" },
  { id: "plaintext", label: "Plaintext request", summary: "Hardened profile: the request arrived over HTTP.", token_scenario: "writer_valid", tool: "close_ticket", scheme: "http", origin: "http://127.0.0.1:5222", host: "127.0.0.1:5222", expect: "deny" },
];

export type StageRowState = "allow" | "deny" | "skipped";

export interface StageRow {
  name: StageName;
  label: string;
  state: StageRowState;
  reason: string;
  code: string | null;
  httpStatus: number | null;
}

/** Order the trace's stages along the documented path. A stage missing from the trace is skipped. */
export function stageRows(trace: GateTrace): StageRow[] {
  const byName = new Map<StageName, GateStage>(trace.stages.map((stage) => [stage.name, stage]));
  return STAGE_ORDER.map((name) => {
    const stage = byName.get(name);
    return {
      name,
      label: STAGE_LABELS[name],
      state: stage?.decision === "allow" || stage?.decision === "deny" ? stage.decision : "skipped",
      reason: stage?.reason ?? "Not reached: an earlier stage stopped the request",
      code: stage?.code ?? null,
      httpStatus: stage?.http_status ?? null,
    };
  });
}

/**
 * The packet visits each stage in order. It stops at the denying stage, or at the last stage on allow.
 * The returned indexes are the nodes the animation lights up, one per tick.
 */
export function animationPlan(rows: StageRow[]): number[] {
  const denied = rows.findIndex((row) => row.state === "deny");
  const last = denied === -1 ? rows.length - 1 : denied;
  return Array.from({ length: last + 1 }, (_, index) => index);
}

export function headline(trace: GateTrace): string {
  if (trace.outcome === "allow") return "Allowed: the request reached the tool.";
  const denial = trace.stages.find((stage) => stage.name === trace.denied_at);
  const label = trace.denied_at ? STAGE_LABELS[trace.denied_at] : "a control";
  const status = denial?.http_status ? `, HTTP ${denial.http_status}` : "";
  return `Denied at ${label}${status}${denial?.code ? ` (${denial.code})` : ""}.`;
}

/** Whether the server's answer matches the scenario's documented expectation. */
export function matchesExpectation(scenario: Scenario, trace: GateTrace): boolean {
  return trace.outcome === scenario.expect;
}
