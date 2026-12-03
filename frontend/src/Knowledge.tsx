import { useEffect, useState } from "react";
import { ArrowRight, BookOpen, CheckCircle2, Code2, KeyRound, Layers, ShieldCheck, XCircle } from "lucide-react";
import { apiFetch } from "./api";
import { glossary, tools } from "./knowledge-data";

export const sourceModules = [
  "gate", "tls", "origin", "rate_limit", "bearer", "jwt_validator", "scopes", "passthrough", "redaction",
  "server", "transport", "tool_search_tickets", "tool_close_ticket", "resilience", "ticket_system", "store", "main",
] as const;

const moduleCaptions: Record<string, string> = {
  gate: "The request path. Orders the controls, stops at the first denial and records each decision.",
  tls: "Refuses plaintext when REQUIRE_HTTPS is on, sends HSTS, and trusts X-Forwarded-Proto only from the ingress.",
  origin: "Host allowlist against DNS rebinding, Origin allowlist against cross-site browser requests.",
  rate_limit: "Per-client token bucket with Retry-After. Runs before token validation.",
  bearer: "Accepts a single Authorization: Bearer token. Query-string tokens are never read.",
  jwt_validator: "RS256 only. Issuer, audience, expiry, required claims and signature, in that order.",
  scopes: "The single map from tool to scope. Unknown tools are denied by default.",
  passthrough: "Blocks forwarding the caller's token downstream. Downstream calls use the service credential.",
  redaction: "Removes tokens and secret-named fields from logs, spans and audit detail.",
  server: "The official mcp Server. Scope check, concurrency cap, tool deadline and audit before the reply.",
  transport: "The streamable HTTP passthrough to the SDK session manager, in stateless JSON mode.",
  tool_search_tickets: "A read-only tool. Tenant from the token, input models that forbid extra fields.",
  tool_close_ticket: "A side effect with an idempotency key. A lost acknowledgement is never retried.",
  resilience: "Total deadline and bounded retries for reads. One attempt for writes, unknown outcome on timeout.",
  ticket_system: "The downstream adapter. Uses the service credential and checks it on every call.",
  store: "Tenant-scoped persistence, idempotency records and the audit trail.",
  main: "FastAPI routes, the protected MCP operation, fixture-only helpers and error envelopes.",
};

/** The gate as an infographic: a request crosses six stages, and any stage can end it. */
export function GateInfographic() {
  const stages = ["TLS", "Origin", "Rate", "Token", "Scope", "Tool"];
  return (
    <figure className="card flow-figure" aria-label="Request path through the security controls">
      <svg viewBox="0 0 940 210" role="img" aria-labelledby="gate-info-title">
        <title id="gate-info-title">Six stages in order. Each stage can deny the request, and a denial stops the path.</title>
        <path className="flow-track" d="M70 96 H870" />
        <path className="flow-pulse" d="M70 96 H870" />
        {stages.map((label, index) => {
          const x = 70 + index * 160;
          return (
            <g key={label}>
              <rect x={x - 58} y={68} width={116} height={56} rx={12} className={index === 3 ? "node-back" : "node-step"} />
              <text x={x} y={101} textAnchor="middle" className="svg-label">{label}</text>
              <path d={`M${x + 60} 96 L${x + 100} 96`} className="deny-arrow" />
              <path d={`M${x + 88} 84 L${x + 102} 98 M${x + 102} 84 L${x + 88} 98`} className="deny-x" />
            </g>
          );
        })}
        <text x={470} y={160} textAnchor="middle" className="svg-caption">a red cross marks where a denial ends the request; the tool never runs</text>
        <text x={470} y={190} textAnchor="middle" className="svg-caption">HTTP 401 for token refusals, 403 for origin and scope, 429 for rate, with a taxonomy code</text>
      </svg>
      <figcaption>Order matters: the cheap, unauthenticated checks run first, so forged traffic never reaches token parsing or the tool.</figcaption>
    </figure>
  );
}

/** A token as three parts, and the checks applied to each. */
export function TokenAnatomy() {
  return (
    <figure className="card token-anatomy" aria-label="Anatomy of a validated bearer token">
      <div className="token-parts" aria-hidden="true">
        <span className="part header">header <small>alg RS256, kid</small></span>
        <span className="part payload">payload <small>iss, aud, exp, sub, tenant_id, scope</small></span>
        <span className="part signature">signature <small>checked against the JWKS key</small></span>
      </div>
      <ol className="check-list">
        <li><CheckCircle2 size={15} /> alg is on the allowlist (RS256); none and HS256 are refused first</li>
        <li><CheckCircle2 size={15} /> kid selects a published key; the signature verifies</li>
        <li><CheckCircle2 size={15} /> iss equals the configured issuer</li>
        <li><CheckCircle2 size={15} /> aud contains this resource, p22-ticket-mcp</li>
        <li><CheckCircle2 size={15} /> exp, iat and required claims present, within leeway</li>
        <li><CheckCircle2 size={15} /> scope is then checked per tool, not per token</li>
      </ol>
      <figcaption>Every failed check is a 401 with a reason code. The payload is untrusted text until the signature verifies.</figcaption>
    </figure>
  );
}

export function Architecture() {
  return (
    <div className="architecture" aria-label="Four stages: prove the transport, prove the caller, authorise the tool, record">
      {[
        ["01", "Transport and origin", "HTTPS, allowlisted Host and Origin"],
        ["02", "Token", "Signed, right issuer and audience, unexpired"],
        ["03", "Scope", "This tool needs one scope; deny by default"],
        ["04", "Record", "Audit by hashed subject, then reply"],
      ].map(([number, title, caption], index) => (
        <div className="arch-pair" key={number}>
          <div className={`arch-node node-${index}`}><span>{number}</span><strong>{title}</strong><small>{caption}</small></div>
          {index < 3 && <ArrowRight className="flow-arrow" size={18} />}
        </div>
      ))}
    </div>
  );
}

export function ReadWriteFigure() {
  return (
    <figure className="card read-write" aria-label="Reads retry within a deadline; writes that lose their acknowledgement are not retried">
      <div className="rw-col">
        <h3>Read (search_tickets, get_ticket)</h3>
        <p>Timeout, then a bounded retry, within one total deadline. Exhausted: dependency_timeout, retryable.</p>
        <span className="tag">safe to repeat</span>
      </div>
      <div className="rw-col">
        <h3>Write (close_ticket)</h3>
        <p>One attempt. A timeout or lost acknowledgement is unknown_remote_outcome. Reconcile by reading; never retry blindly.</p>
        <span className="tag warn">side effect may have happened</span>
      </div>
      <XCircle className="teal" size={18} aria-hidden="true" />
    </figure>
  );
}

export default function Knowledge({ page, module, setModule }: {
  page: string; module: string; setModule: (module: string) => void;
}) {
  const [source, setSource] = useState("");
  const [sourceError, setSourceError] = useState("");

  useEffect(() => {
    if (page !== "Code Explained") return;
    setSourceError("");
    apiFetch<{ source: string }>(`/api/v1/code/${module}`)
      .then((body) => setSource(body.source))
      .catch((failure: unknown) => setSourceError(failure instanceof Error ? failure.message : "Could not load source"));
  }, [page, module]);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">KNOWLEDGE BASE / P22</span>
        <h1>{page}</h1>
        <p>How a remote MCP server is hardened: who may connect, what they may call, and what the server refuses.</p>
      </div>
      {page === "About this Project" && <>
        <article className="hero knowledge-hero">
          <div>
            <span className="pill">CHAPTER 26 / MCP SECURITY</span>
            <h2>Authenticate first.<br />Authorise each tool.<br />Refuse by default.</h2>
            <p>A remote MCP server accepts OAuth 2.0 bearer tokens, validates their issuer, audience, expiry and signature, and checks one scope per tool. Origin and Host checks stop browser-based attacks. Rate limits, token non-passthrough and redaction limit the blast radius.</p>
          </div>
          <KeyRound size={100} strokeWidth={1} aria-hidden="true" />
        </article>
        <Architecture />
        <GateInfographic />
        <div className="knowledge-grid">
          <TokenAnatomy />
          <ReadWriteFigure />
        </div>
        <div className="knowledge-grid">
          <article className="card"><ShieldCheck className="teal" /><h2>Deny by default</h2>
            <p>An unknown tool, a missing scope, a foreign origin or an unverifiable token each end the request. Nothing is granted by omission.</p></article>
          <article className="card"><BookOpen className="teal" /><h2>Tokens are never passed on</h2>
            <p>Downstream calls carry the service credential and a verified subject. The caller's token is checked against the outbound headers and refused if found.</p></article>
          <article className="card"><Layers className="teal" /><h2>Failures are results</h2>
            <p>Every refusal has a code and a retry flag. A write with an unknown outcome is never retried silently.</p></article>
          <article className="card"><CheckCircle2 className="teal" /><h2>What is not claimed</h2>
            <p>This is a fixture deployment. Live Azure, a real identity provider and a certified threat model are not verified. The docs list each gap.</p></article>
        </div>
      </>}
      {page === "Term Glossary" && <div className="glossary-grid">{glossary.map(([term, definition], index) =>
        <article className="card" key={term}><span className="term-number">{String(index + 1).padStart(2, "0")}</span>
          <h2>{term}</h2><p>{definition}</p></article>)}</div>}
      {page === "Tools & Frameworks" && <div className="tools-grid">{tools.map(([name, description, tag]) =>
        <article className="card tool-card" key={name}><span className="tag">{tag}</span><Layers size={24} className="teal" />
          <h2>{name}</h2><p>{description}</p></article>)}</div>}
      {page === "Code Explained" && <>
        <div className="card code-intro"><Code2 className="teal" /><div><h2>Read the code that is actually running</h2>
          <p>These are allowlisted backend modules, read from the API. Keys, environment files and configuration values are never exposed.</p></div></div>
        <div className="tabs" role="tablist" aria-label="Source modules">{sourceModules.map((name) =>
          <button key={name} role="tab" aria-selected={module === name} className={module === name ? "selected" : ""} onClick={() => setModule(name)}>{name}.py</button>)}</div>
        <div className="code-caption">{moduleCaptions[module]}</div>
        {sourceError && <div className="error-banner" role="alert">{sourceError}</div>}
        <pre className="source-code"><code>{source || "Loading source..."}</code></pre>
      </>}
    </section>
  );
}
