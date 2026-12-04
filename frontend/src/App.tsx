import { useCallback, useState } from "react";
import { Activity, BookOpen, Braces, CircleHelp, Code2, Info, KeyRound, Layers, Plug, Route, ShieldCheck, Terminal, X } from "lucide-react";
import { apiFetch, ApiFailure } from "./api";
import ApiExplorer from "./ApiExplorer";
import Controls from "./Controls";
import Knowledge from "./Knowledge";
import Quiz from "./Quiz";
import BookLink from "./BookLink";
import RequestPath from "./RequestPath";
import TicketsAudit from "./TicketsAudit";
import ToolConsole from "./ToolConsole";
import type { Exchange, FixtureToken } from "./types";

const workspacePages = ["Request Path", "Tool Console", "Tickets & Audit", "Controls"];
const knowledgePages = ["About this Project", "From the Book", "Code Explained", "Tools & Frameworks", "Term Glossary", "API Explorer"];
const mintOptions = [
  ["reader_valid", "Reader (tickets.read)"],
  ["writer_valid", "Writer (tickets.read, tickets.write)"],
  ["other_tenant_writer", "Other tenant writer"],
  ["ops_valid", "Operator (ops.read)"],
  ["forged_signature", "Forged signature (should fail)"],
  ["wrong_audience", "Wrong audience (should fail)"],
  ["expired", "Expired (should fail)"],
] as const;
const pageIcons: Record<string, typeof Info> = {
  "Request Path": Route, "Tool Console": Terminal, "Tickets & Audit": Activity, Controls: Plug,
  "About this Project": Info, "Code Explained": Code2, "Tools & Frameworks": Layers,
  "Term Glossary": BookOpen, "API Explorer": Braces, "Check My Understanding": CircleHelp,
};

export default function App() {
  const [page, setPage] = useState("Request Path");
  const [token, setToken] = useState<string | null>(null);
  const [tokenScenario, setTokenScenario] = useState("");
  const [mintChoice, setMintChoice] = useState<string>(mintOptions[0][0]);
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [error, setError] = useState("");
  const [module, setModule] = useState("gate");
  const [busy, setBusy] = useState(false);

  const record = useCallback((exchange: Exchange) => {
    setExchanges((previous) => [exchange, ...previous].slice(0, 30));
  }, []);

  const mint = async () => {
    setBusy(true);
    setError("");
    try {
      const body = await apiFetch<FixtureToken>("/api/v1/fixtures/tokens", undefined, {
        method: "POST",
        body: JSON.stringify({ scenario: mintChoice }),
      });
      setToken(body.token);
      setTokenScenario(body.scenario);
      setExchanges([]);
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : "Could not mint a fixture token");
    } finally {
      setBusy(false);
    }
  };

  const mintCard = (
    <form className="connection-card card" onSubmit={(event) => { event.preventDefault(); void mint(); }}>
      <div>
        <strong>Choose a fixture identity</strong>
        <p>Fixture tokens are signed by the local test issuer and kept in memory only. Use the forged, wrong-audience or expired options to see the gate refuse them.</p>
      </div>
      <label htmlFor="mint-scenario">Token scenario
        <select id="mint-scenario" value={mintChoice} onChange={(event) => setMintChoice(event.target.value)}>
          {mintOptions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <button className="primary" disabled={busy}>{busy ? "Minting..." : "Mint token"}</button>
    </form>
  );

  const nav = (label: string, sub = false) => {
    const Icon = pageIcons[label] ?? Info;
    return (
      <button key={label} className={`nav-item ${page === label ? "active" : ""} ${sub ? "sub" : ""}`}
        aria-current={page === label ? "page" : undefined} onClick={() => setPage(label)}>
        <Icon size={17} /><span>{label}</span>{page === label && <span className="nav-indicator" />}
      </button>
    );
  };

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-icon"><KeyRound size={23} /></div><div>AGENT<span>ENGINEERING LABS</span></div></div>
        <div className="project-switch"><span className="project-icon">22</span><div>Secure MCP<small>Volume 05 / Project 22</small></div></div>
        <nav aria-label="Main navigation">
          <span className="nav-label">WORKSPACE</span>
          {workspacePages.map((label) => nav(label))}
          <span className="nav-label knowledge-label"><BookOpen size={13} /> KNOWLEDGE BASE</span>
          {knowledgePages.map((label) => nav(label, true))}
        </nav>
        <div className="sidebar-bottom">
          {nav("Check My Understanding")}
          <div className="environment"><span className={`connection-dot ${token ? "online" : ""}`} />
            <div>{token ? "Token held in memory" : "No token minted"}<small>{token ? tokenScenario : "Mint one to call protected tools"}</small></div>
            {token && <button className="icon-button" aria-label="Forget token" onClick={() => { setToken(null); setTokenScenario(""); setExchanges([]); }}><X size={15} /></button>}
          </div>
        </div>
      </aside>
      <div className="main-shell">
        <header className="topbar">
          <div>Projects / <span>P22</span> / <strong>{page}</strong></div>
          <span className="top-label"><ShieldCheck size={14} /> Deny by default</span>
        </header>
        <main>
          {error && <div className="error-banner" role="alert">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={16} /></button></div>}
          {page === "Request Path" && <RequestPath />}
          {page === "Tool Console" && <ToolConsole token={token} exchanges={exchanges} record={record} mintCard={mintCard} />}
          {page === "Tickets & Audit" && <TicketsAudit token={token} mintCard={mintCard} />}
          {page === "Controls" && <Controls />}
          {["About this Project", "Term Glossary", "Tools & Frameworks", "Code Explained"].includes(page) && (
            <Knowledge page={page} module={module} setModule={setModule} />
          )}
          {page === "API Explorer" && <ApiExplorer />}
          {page === "From the Book" && <BookLink />}
        {page === "Check My Understanding" && <Quiz />}
        </main>
      </div>
    </div>
  );
}
