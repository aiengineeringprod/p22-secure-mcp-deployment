import { useEffect, useMemo, useState } from "react";
import { Play, Route } from "lucide-react";
import { apiFetch } from "./api";
import { animationPlan, headline, matchesExpectation, scenarios, STAGE_ORDER, stageRows, type StageRow } from "./logic";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";
import type { GateTrace } from "./types";

const NODE_X = [70, 230, 390, 550, 710, 870];
const TICK_MS = 480;

const placeholderRows: StageRow[] = STAGE_ORDER.map((name) => ({
  name, label: name === "tls" ? "TLS" : name[0].toUpperCase() + name.slice(1), state: "skipped",
  reason: "Not run yet", code: null, httpStatus: null,
}));

export default function RequestPath() {
  const [scenarioId, setScenarioId] = useState(scenarios[0].id);
  const [trace, setTrace] = useState<GateTrace | null>(null);
  const [visible, setVisible] = useState(-1);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const reduced = usePrefersReducedMotion();
  const scenario = scenarios.find((item) => item.id === scenarioId) ?? scenarios[0];
  const rows = useMemo(() => (trace ? stageRows(trace) : placeholderRows), [trace]);
  const plan = useMemo(() => (trace ? animationPlan(stageRows(trace)) : []), [trace]);
  const finished = trace !== null && (plan.length === 0 || visible === plan[plan.length - 1]);

  useEffect(() => {
    if (!trace || plan.length === 0) return;
    if (reduced) {
      setVisible(plan[plan.length - 1]);
      return;
    }
    setVisible(plan[0]);
    let tick = 1;
    const timer = window.setInterval(() => {
      if (tick >= plan.length) {
        window.clearInterval(timer);
        return;
      }
      setVisible(plan[tick]);
      tick += 1;
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [trace, plan, reduced]);

  const run = async () => {
    setBusy(true);
    setError("");
    setTrace(null);
    setVisible(-1);
    try {
      const body = await apiFetch<GateTrace>("/api/v1/gate/trace", undefined, {
        method: "POST",
        body: JSON.stringify({
          token_scenario: scenario.token_scenario,
          tool: scenario.tool,
          scheme: scenario.scheme,
          origin: scenario.origin,
          host: scenario.host,
          profile: "hardened",
        }),
      });
      setTrace(body);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The trace could not run");
    } finally {
      setBusy(false);
    }
  };

  const packetX = visible < 0 ? NODE_X[0] - 40 : NODE_X[visible];
  const nodeState = (row: StageRow, index: number) => {
    if (row.state === "skipped") return "skipped";
    if (index > visible) return "pending";
    return row.state;
  };

  return (
    <section className="fade-in request-path">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / SECURE GATE</span>
        <h1>Request Path</h1>
        <p>
          Each request crosses the controls in order: TLS, origin, rate, token, scope, tool. The server runs the
          same gate that protects /mcp and reports the stage that decided. Choose a scenario and run it.
        </p>
      </div>

      <div className="card path-controls">
        <label htmlFor="scenario">Scenario
          <select id="scenario" value={scenarioId} onChange={(event) => { setScenarioId(event.target.value); setTrace(null); }}>
            {scenarios.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
          </select>
        </label>
        <p className="scenario-summary">{scenario.summary}</p>
        <button className="primary" onClick={() => { void run(); }} disabled={busy}>
          <Play size={15} /> {busy ? "Running..." : "Run request"}
        </button>
      </div>

      {error && <div className="error-banner" role="alert">{error}</div>}

      <figure className="card gate-figure" aria-label="Request path through the security controls">
        <svg viewBox="0 0 940 200" role="img" aria-labelledby="gate-title">
          <title id="gate-title">A request passes TLS, origin, rate, token, scope and tool checks. A denial stops it at the deciding control.</title>
          <path className="gate-track" d="M70 100 H870" />
          {rows.map((row, index) => {
            const state = nodeState(row, index);
            return (
              <g key={row.name} className={`gate-node-group ${state}`}>
                <rect x={NODE_X[index] - 58} y={66} width={116} height={68} rx={12} className={`gate-node node-${state}`} />
                <text x={NODE_X[index]} y={93} textAnchor="middle" className="gate-label">{row.label}</text>
                <text x={NODE_X[index]} y={115} textAnchor="middle" className="gate-state">
                  {state === "pending" ? "waiting" : state === "skipped" ? "not reached" : state === "allow" ? "allowed" : "denied"}
                </text>
              </g>
            );
          })}
          <g className="packet" style={{ transform: `translate(${packetX}px, 100px)` }} aria-hidden="true">
            <circle r="9" />
          </g>
          <text x={470} y={180} textAnchor="middle" className="gate-caption">
            deny by default: the first control that refuses ends the request
          </text>
        </svg>
        <figcaption>
          {trace && finished ? (
            <strong className={trace.outcome === "allow" ? "outcome-allow" : "outcome-deny"} role="status">{headline(trace)}</strong>
          ) : trace ? (
            <span role="status">Evaluating the path...</span>
          ) : (
            <span>Run a scenario to animate the path.</span>
          )}
        </figcaption>
      </figure>

      {trace && finished && (
        <p className="expectation">
          Scenario expects <strong>{scenario.expect}</strong>. The server answered <strong>{trace.outcome}</strong>
          {matchesExpectation(scenario, trace) ? ", as expected." : ", which differs from the expectation."}
        </p>
      )}

      <div className="card stage-card">
        <h2>Stage decisions</h2>
        <ol className="stage-list" aria-label="Stage decisions">
          {rows.map((row, index) => (
            <li key={row.name} className={`stage-row ${nodeState(row, index)}`}>
              <span className="stage-name">{row.label}</span>
              <span className="stage-badge">{nodeState(row, index) === "pending" ? "waiting" : row.state === "skipped" ? "skipped" : row.state}</span>
              <span className="stage-reason">{nodeState(row, index) === "pending" ? "" : row.reason}{row.code ? ` [${row.code}${row.httpStatus ? `, HTTP ${row.httpStatus}` : ""}]` : ""}</span>
            </li>
          ))}
        </ol>
        <p className="path-note"><Route size={14} /> Reduced-motion viewers see the final state immediately. Rate limiting is shown as its own stage.</p>
      </div>
    </section>
  );
}
