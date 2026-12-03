import type { JsonRpcResponse, ToolResult } from "./types";

export const PROTOCOL_VERSION = "2025-06-18";

let nextId = 1;

/** Build a JSON-RPC 2.0 request. Ids increase for each call in this browser session. */
export function buildRequest(method: string, params?: Record<string, unknown>) {
  const body: { jsonrpc: "2.0"; id: number; method: string; params?: Record<string, unknown> } = {
    jsonrpc: "2.0",
    id: nextId++,
    method,
  };
  if (params !== undefined) body.params = params;
  return body;
}

export type ParsedArguments = { ok: true; value: Record<string, unknown> } | { ok: false; error: string };

/** Only a JSON object is accepted as tool arguments. */
export function parseArguments(text: string): ParsedArguments {
  let value: unknown;
  try {
    value = JSON.parse(text || "{}");
  } catch {
    return { ok: false, error: "Arguments must be valid JSON" };
  }
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return { ok: false, error: "Arguments must be a JSON object" };
  }
  return { ok: true, value: value as Record<string, unknown> };
}

export interface Classified {
  kind: "success" | "tool_error" | "protocol_error" | "transport_error";
  code: string | null;
  message: string;
  retryable: boolean | null;
}

/** Classify a reply. A 401 or 403 from the gate is a transport-level refusal, not a tool result. */
export function classify(status: number, response: JsonRpcResponse | null): Classified {
  if (status >= 400 || response === null) {
    return { kind: "transport_error", code: String(status), message: `HTTP ${status} refused by the gate`, retryable: null };
  }
  if (response.error) {
    return { kind: "protocol_error", code: String(response.error.code), message: response.error.message, retryable: null };
  }
  const result = response.result as ToolResult | undefined;
  if (result && result.isError) {
    const error = (result.structuredContent?.error ?? {}) as { code?: string; message?: string; retryable?: boolean };
    return {
      kind: "tool_error",
      code: error.code ?? null,
      message: error.message ?? "Tool error",
      retryable: typeof error.retryable === "boolean" ? error.retryable : null,
    };
  }
  return { kind: "success", code: null, message: "Completed", retryable: null };
}

/** POST one JSON-RPC message to the stateless streamable HTTP endpoint with a bearer token. */
export async function postMcp(token: string, body: unknown, fetchImpl: typeof fetch = fetch) {
  const started = performance.now();
  const response = await fetchImpl("/mcp", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json, text/event-stream",
      "MCP-Protocol-Version": PROTOCOL_VERSION,
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(body),
  });
  const text = await response.text();
  const json = text ? (JSON.parse(text) as unknown) : null;
  return { status: response.status, json, milliseconds: Math.round(performance.now() - started) };
}
