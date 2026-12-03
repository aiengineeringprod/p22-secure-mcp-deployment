import { useState } from "react";
import { Send } from "lucide-react";
import { buildRequest, classify, parseArguments, postMcp } from "./jsonrpc";
import type { Exchange, JsonRpcResponse, ToolResult } from "./types";

export const toolTemplates: Record<string, string> = {
  search_tickets: '{\n  "query": "password",\n  "status": "any",\n  "limit": 5\n}',
  get_ticket: '{\n  "ticket_id": "TKT-1001"\n}',
  close_ticket: '{\n  "ticket_id": "TKT-1002",\n  "idempotency_key": "console-close-0001"\n}',
};

interface Props {
  token: string | null;
  exchanges: Exchange[];
  record: (exchange: Exchange) => void;
  mintCard: React.ReactNode;
}

export default function ToolConsole({ token, exchanges, record, mintCard }: Props) {
  const [tool, setTool] = useState("search_tickets");
  const [argsText, setArgsText] = useState(toolTemplates.search_tickets);
  const [result, setResult] = useState<string>("");
  const [busy, setBusy] = useState(false);

  const chooseTool = (name: string) => {
    setTool(name);
    setArgsText(toolTemplates[name]);
  };

  const send = async (method: "tools/call" | "tools/list") => {
    if (!token) return;
    setBusy(true);
    try {
      const body =
        method === "tools/list"
          ? buildRequest("tools/list")
          : (() => {
              const parsed = parseArguments(argsText);
              if (!parsed.ok) throw new Error(parsed.error);
              return buildRequest("tools/call", { name: tool, arguments: parsed.value });
            })();
      const reply = await postMcp(token, body);
      const json = reply.json as JsonRpcResponse | null;
      record({
        id: (body as { id: number }).id,
        method,
        httpStatus: reply.status,
        milliseconds: reply.milliseconds,
        request: body,
        response: reply.json,
        at: new Date().toLocaleTimeString(),
      });
      const classified = classify(reply.status, json);
      const toolResult = json?.result as ToolResult | undefined;
      setResult(
        classified.kind === "success" || classified.kind === "tool_error"
          ? `${classified.kind === "success" ? "Success" : `Tool error ${classified.code}`}: ${classified.message}`
          : `${classified.kind === "transport_error" ? "Gate refused" : "Protocol error"}: ${classified.message}`,
      );
      if (toolResult?.isError === undefined && reply.status === 200 && method === "tools/list") {
        setResult("Listed tools");
      }
    } catch (failure) {
      setResult(failure instanceof Error ? failure.message : "The request failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / MCP</span>
        <h1>Tool Console</h1>
        <p>Send JSON-RPC to the protected /mcp endpoint with the token you chose. Every reply shows the gate's decision.</p>
      </div>
      {!token && mintCard}
      {token && (
        <div className="console-grid">
          <div className="card console-form">
            <label htmlFor="tool">Tool
              <select id="tool" value={tool} onChange={(event) => chooseTool(event.target.value)}>
                <option value="search_tickets">search_tickets (tickets.read)</option>
                <option value="get_ticket">get_ticket (tickets.read)</option>
                <option value="close_ticket">close_ticket (tickets.write, side effect)</option>
              </select>
            </label>
            <label htmlFor="args">Arguments (JSON object)
              <textarea id="args" className="args" rows={7} value={argsText} onChange={(event) => setArgsText(event.target.value)} />
            </label>
            <div className="button-row">
              <button className="primary" disabled={busy} onClick={() => { void send("tools/call"); }}><Send size={14} /> tools/call</button>
              <button className="secondary" disabled={busy} onClick={() => { void send("tools/list"); }}>tools/list</button>
            </div>
            {result && <p className="console-result" role="status">{result}</p>}
          </div>
          <div className="card exchange-log">
            <h2>Exchange log</h2>
            {exchanges.length === 0 && <p>No requests yet.</p>}
            <ol>
              {exchanges.map((exchange) => (
                <li key={`${exchange.id}-${exchange.at}-${exchange.method}`}>
                  <span className="method">{exchange.method}</span>
                  <span className={exchange.httpStatus >= 400 ? "status-deny" : "status-allow"}>HTTP {exchange.httpStatus}</span>
                  <small>{exchange.at} · {exchange.milliseconds} ms</small>
                  <pre>{JSON.stringify(exchange.response, null, 2).slice(0, 700)}</pre>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}
    </section>
  );
}
