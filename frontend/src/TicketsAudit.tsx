import { useEffect, useState } from "react";
import { apiFetch, ApiFailure } from "./api";
import type { AuditEvent, TicketView } from "./types";

export default function TicketsAudit({ token, mintCard }: { token: string | null; mintCard: React.ReactNode }) {
  const [tickets, setTickets] = useState<TicketView[]>([]);
  const [audit, setAudit] = useState<AuditEvent[] | null>(null);
  const [auditNotice, setAuditNotice] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!token) return;
    setError("");
    apiFetch<TicketView[]>("/api/v1/tickets?limit=50", token)
      .then(setTickets)
      .catch((failure: unknown) => setError(failure instanceof ApiFailure ? failure.message : "Tickets could not load"));
    apiFetch<AuditEvent[]>("/api/v1/audit?limit=25", token)
      .then((rows) => { setAudit(rows); setAuditNotice(""); })
      .catch((failure: unknown) => {
        setAudit(null);
        setAuditNotice(failure instanceof ApiFailure && failure.status === 403
          ? "Audit needs ops.read. Mint the ops_valid token to read it."
          : "Audit could not load");
      });
  }, [token]);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / TENANT DATA</span>
        <h1>Tickets &amp; Audit</h1>
        <p>Tickets are scoped to the tenant in the token. The audit trail stores hashed subjects and decisions, never token text.</p>
      </div>
      {!token && mintCard}
      {token && error && <div className="error-banner" role="alert">{error}</div>}
      {token && (
        <>
          <h2 className="subhead">Tickets in this tenant</h2>
          <div className="table-wrap">
            <table className="data-table" aria-label="Tickets">
              <thead><tr><th>Ticket</th><th>Title</th><th>Status</th><th>Priority</th><th>Body (untrusted text)</th></tr></thead>
              <tbody>
                {tickets.map((ticket) => (
                  <tr key={ticket.ticket_id}>
                    <td><code>{ticket.ticket_id}</code></td>
                    <td>{ticket.title}</td>
                    <td><span className={`pill-${ticket.status}`}>{ticket.status}</span></td>
                    <td>{ticket.priority}</td>
                    <td className="body-cell">{ticket.body}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <h2 className="subhead">Audit events (tenant)</h2>
          {auditNotice && <p className="notice">{auditNotice}</p>}
          {audit && (
            <div className="table-wrap">
              <table className="data-table" aria-label="Audit events">
                <thead><tr><th>When</th><th>Tool</th><th>Stage</th><th>Decision</th><th>Code</th><th>Subject (hash)</th></tr></thead>
                <tbody>
                  {audit.map((event) => (
                    <tr key={event.id}>
                      <td>{new Date(event.created_at).toLocaleTimeString()}</td>
                      <td><code>{event.tool}</code></td>
                      <td>{event.stage}</td>
                      <td><span className={event.decision === "deny" ? "status-deny" : "status-allow"}>{event.decision}</span></td>
                      <td>{event.code ?? "-"}</td>
                      <td><code>{event.subject_hash}</code></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}
