import { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { apiFetch } from "./api";
import type { ControlView, TaxonomyEntry } from "./types";

export default function Controls() {
  const [controls, setControls] = useState<ControlView[]>([]);
  const [taxonomy, setTaxonomy] = useState<TaxonomyEntry[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([apiFetch<ControlView[]>("/api/v1/controls"), apiFetch<TaxonomyEntry[]>("/api/v1/taxonomy")])
      .then(([controlRows, taxonomyRows]) => { setControls(controlRows); setTaxonomy(taxonomyRows); })
      .catch((failure: unknown) => setError(failure instanceof Error ? failure.message : "Controls could not load"));
  }, []);

  return (
    <section className="fade-in">
      <div className="section-heading">
        <span className="eyebrow">WORKSPACE / CONTROLS</span>
        <h1>Controls</h1>
        <p>Every control, the stage it runs at and the file that implements it. Error categories are shared by REST and MCP.</p>
      </div>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <div className="table-wrap">
        <table className="data-table" aria-label="Security controls">
          <thead><tr><th>Control</th><th>Stage</th><th>File</th><th>What it does</th></tr></thead>
          <tbody>
            {controls.map((control) => (
              <tr key={control.control + control.file}>
                <td><ShieldCheck size={14} className="teal" /> {control.control}</td>
                <td><span className="tag">{control.stage}</span></td>
                <td><code>{control.file}</code></td>
                <td>{control.summary}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <h2 className="subhead">Error taxonomy</h2>
      <div className="table-wrap">
        <table className="data-table" aria-label="Error taxonomy">
          <thead><tr><th>Category</th><th>HTTP</th><th>Retryable</th><th>Meaning</th></tr></thead>
          <tbody>
            {taxonomy.map((entry) => (
              <tr key={entry.category}>
                <td><code>{entry.category}</code></td>
                <td>{entry.http_status}</td>
                <td>{entry.retryable ? "yes" : "no"}</td>
                <td>{entry.meaning}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
