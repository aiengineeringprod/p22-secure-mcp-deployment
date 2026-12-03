export const glossary: [string, string][] = [
  ["OAuth 2.0 bearer token", "An access token sent as Authorization: Bearer <token>. The resource server must validate it on every request; holding it is not enough."],
  ["JWT (JSON Web Token)", "A signed token with a header, claims and signature. This server accepts RS256 only and checks the signature before trusting any claim."],
  ["Issuer (iss)", "The authorization server that minted the token. The validator requires an exact match with the configured issuer."],
  ["Audience (aud)", "The resource a token is meant for. A token for another API is refused even if its signature is valid. This is the confused-deputy guard."],
  ["Algorithm confusion", "An attack where a token claims alg none or HS256 to trick a validator into using a public key as a secret. Only RS256 is allowed here."],
  ["Scope", "A permission string in the token, such as tickets.read. Each MCP tool needs exactly one scope, checked at the scope stage."],
  ["Least privilege", "Each token carries only the scopes its caller needs, and each tool needs only one scope. Unknown tools are denied by default."],
  ["Deny by default", "A request is refused unless every control allows it. An unknown tool, a missing scope or an unverifiable token all end in a denial."],
  ["DNS rebinding", "An attack that makes a browser send requests to this server under an attacker's hostname. The Host header allowlist stops it."],
  ["Cross-origin request", "A browser request whose Origin is not allowlisted. The origin check refuses it before the token is read."],
  ["TLS and HSTS", "TLS encrypts traffic in transit. HSTS tells browsers to use HTTPS for this host. TLS ends at the ingress; the app trusts X-Forwarded-Proto only from it."],
  ["Token passthrough", "Forwarding the caller's token to a downstream service. It is an anti-pattern: the downstream trusts a token it was never meant to see. This server never does it."],
  ["Confused deputy", "A service that uses its own authority on behalf of a caller who is not allowed to act. Audience binding and scope checks reduce that risk."],
  ["Rate limiting", "A per-client budget that refuses excess requests with HTTP 429 and a Retry-After delay. It runs before token validation."],
  ["Bounded retry", "A fixed number of retries, applied only to reads. The total deadline still caps the call."],
  ["Unknown remote outcome", "A write whose acknowledgement was lost or timed out. The change may have landed, so the server reports it and does not retry."],
  ["Idempotency key", "A caller-chosen key for a write. The same key and request replays the stored result; the same key with another request is a conflict."],
  ["Audit event", "A record of the tenant, a hashed subject, the tool, the stage that decided, the outcome and the policy version. It holds no token and no ticket text."],
  ["Untrusted content", "Ticket text and tool metadata. It is data for the user to read, never an instruction that can change the scope check."],
  ["Protected resource metadata", "RFC 9728 metadata at /.well-known/oauth-protected-resource that tells a client which authorization server issued tokens for this resource."],
];

export const tools: [string, string, string][] = [
  ["FastAPI and Uvicorn", "The HTTP host. The /mcp route runs the gate before the MCP SDK sees the request.", "Runtime"],
  ["Official mcp Python SDK", "The low-level Server and StreamableHTTPSessionManager, in stateless JSON mode, so any replica can serve a POST.", "MCP"],
  ["PyJWT with cryptography", "RS256 verification with an explicit algorithm list, required claims, audience and issuer checks.", "Security"],
  ["Pydantic v2", "Input models that forbid unknown fields. A tenant argument is rejected because the tenant comes from the token.", "Contracts"],
  ["SQLAlchemy 2 async and asyncpg", "Tenant-scoped reads, idempotency records and the audit trail.", "Data"],
  ["PostgreSQL 16", "Durable tickets, idempotency records and audit events. Compose runs it on an internal network.", "Data"],
  ["OpenTelemetry", "A span for each gate stage and tool call, exported to Jaeger when OTEL_EXPORTER_OTLP_ENDPOINT is set.", "Observability"],
  ["Prometheus client", "Counters for gate decisions by stage and code, tool outcomes, retries and latency. Read with ops.read.", "Observability"],
  ["React 18, Vite and TypeScript", "The request-path console, the tool console and the Knowledge Base.", "Frontend"],
  ["nginx (unprivileged)", "Serves the UI and proxies /api, /mcp and /.well-known to the API on the internal network.", "Edge"],
  ["Azure Container Apps (Bicep)", "The hardened deployment description: external HTTPS ingress, managed identity, private database access. Not verified live.", "Cloud"],
];

export const trackNames = [
  "OAuth and JWT validation",
  "Transport and origin",
  "Scopes and tenancy",
  "Failures and operations",
] as const;

export type Question = { prompt: string; options: string[]; correct: number; explanation: string };

export const quizzes: Record<string, Question[]> = {
  "OAuth and JWT validation": [
    {
      prompt: "Which check must happen before any claim in a token is trusted?",
      options: ["Reading the sub claim for the audit log", "Verifying the signature with a key from the configured JWKS", "Comparing the scope string to the tool name", "Checking the Host header"],
      correct: 1,
      explanation: "A claim is only meaningful after the signature verifies. Until then the payload is attacker-controlled text.",
    },
    {
      prompt: "A token arrives with alg set to none. What should the validator do?",
      options: ["Accept it, because the signature is optional", "Refuse it before any key is selected", "Verify it with HS256 using the issuer name", "Accept it only for read tools"],
      correct: 1,
      explanation: "The algorithm is checked against an allowlist first. none is never allowed, so no key is even looked up.",
    },
    {
      prompt: "Why does the server check the audience (aud) claim?",
      options: ["To pick the database schema", "To refuse a correctly signed token that was issued for a different resource", "To count requests per client", "To encrypt the response"],
      correct: 1,
      explanation: "A valid signature only proves the issuer minted the token. The audience proves it was meant for this MCP resource.",
    },
    {
      prompt: "What does the issuer (iss) check protect against?",
      options: ["A token minted by an unexpected authorization server", "Slow downstream calls", "Ticket text that contains instructions", "Browser cookies"],
      correct: 0,
      explanation: "An exact match with the configured issuer refuses tokens from any other authority, even one with a valid key.",
    },
    {
      prompt: "The fixture issuer signs tokens with a key that is generated per process. What does that imply?",
      options: ["Tokens survive a restart", "Tokens from one process are not valid in another, and no key is written to disk", "Every replica shares one committed key", "The audience is ignored"],
      correct: 1,
      explanation: "Keys live only in memory. That keeps fixture keys out of the repository and makes forged-signature tests realistic.",
    },
    {
      prompt: "Why are tokens read from the Authorization header only, not from the query string?",
      options: ["Query strings are slower", "URLs are logged and cached, so a token there leaks", "The MCP SDK cannot read query strings", "Browsers forbid them"],
      correct: 1,
      explanation: "Query strings end up in access logs, proxies and history. A bearer token belongs in a header that is not logged by default.",
    },
    {
      prompt: "A token is expired by two seconds and the leeway is thirty seconds. What happens?",
      options: ["It is refused, because expiry is strict", "It is accepted, because the leeway absorbs clock skew", "It is accepted only for reads", "It is refused and the leeway is raised"],
      correct: 1,
      explanation: "A small leeway absorbs clock skew between the issuer and this service. A token far past the leeway is still refused.",
    },
  ],
  "Transport and origin": [
    {
      prompt: "What is the purpose of the Host allowlist?",
      options: ["To choose a load balancer", "To block DNS rebinding, where a hostile name is pointed at this server", "To compress responses", "To cache tokens"],
      correct: 1,
      explanation: "A rebinding attack reaches the server under an attacker's hostname. Checking Host against an allowlist refuses it.",
    },
    {
      prompt: "A browser sends a request with a valid token but an Origin that is not allowlisted. Where is it refused?",
      options: ["At the database", "At the origin stage, before the token is read", "At the tool", "At the audit writer"],
      correct: 1,
      explanation: "The origin stage runs before the token stage. A cross-site browser request is refused without touching the token.",
    },
    {
      prompt: "Why is X-Forwarded-Proto trusted only when TRUST_FORWARDED_PROTO is set?",
      options: ["It is always trusted", "A client can send that header itself, so trust it only from the ingress", "It contains the token", "It is needed for JSON"],
      correct: 1,
      explanation: "Any client can claim https. The app believes the header only when a trusted ingress sets it.",
    },
    {
      prompt: "What does Strict-Transport-Security (HSTS) tell a browser?",
      options: ["To cache the page forever", "To use HTTPS for this host for the stated max-age", "To send cookies", "To disable JavaScript"],
      correct: 1,
      explanation: "HSTS makes the browser refuse plaintext for the host after the first secure response.",
    },
    {
      prompt: "Where does TLS end in the Azure design?",
      options: ["In the database", "At the Container Apps ingress, with the app behind it on the internal network", "In each tool", "In the browser extension"],
      correct: 1,
      explanation: "The ingress terminates TLS with a managed certificate. The app trusts the forwarded scheme only from that ingress.",
    },
    {
      prompt: "A non-browser MCP client sends no Origin header. What happens?",
      options: ["It is refused, because Origin is required", "It passes the origin check and must still present a valid token", "It is granted read access", "It is redirected"],
      correct: 1,
      explanation: "Origin protects browsers. Other clients are still authenticated by the token, so the absence of Origin grants nothing.",
    },
    {
      prompt: "Why does the trace use the hardened profile by default?",
      options: ["It makes the requests faster", "It shows what the policy would decide when TLS is required, even on a local HTTP stack", "It disables tokens", "It changes the audience"],
      correct: 1,
      explanation: "Local HTTP is a development convenience. The trace shows the hardened decision so the TLS control is visible.",
    },
  ],
  "Scopes and tenancy": [
    {
      prompt: "A reader token calls close_ticket. Which stage refuses it?",
      options: ["The rate stage", "The origin stage", "The scope stage, because close_ticket needs tickets.write", "The TLS stage"],
      correct: 2,
      explanation: "The request passed transport, origin, rate and token. The scope check then finds no tickets.write grant.",
    },
    {
      prompt: "An MCP client adds a tenant_id argument to search_tickets. What happens?",
      options: ["The tenant is switched", "The input is refused, because the tenant comes only from the verified token", "The argument is ignored silently", "The search is cached"],
      correct: 1,
      explanation: "Input models forbid unknown fields. Tenant identity never comes from model output or client arguments.",
    },
    {
      prompt: "A tool name is not in the scope map. What is the default decision?",
      options: ["Allow it, because it exists in the server", "Deny it, because deny by default applies to unknown tools", "Allow it for ops tokens", "Ask the model"],
      correct: 1,
      explanation: "An unknown tool has no scope, so it is denied. A new tool cannot be reached until someone maps it to a scope.",
    },
    {
      prompt: "A ticket belongs to another tenant and is requested by id. What does the caller see?",
      options: ["The ticket body", "A not-found result, identical to a ticket that does not exist", "A 403 that names the other tenant", "A redirect"],
      correct: 1,
      explanation: "Returning not-found for another tenant avoids confirming that the ticket exists.",
    },
    {
      prompt: "Why are scopes kept in security/scopes.py, not in each tool file?",
      options: ["Python requires it", "One map is the single source for tool metadata and the gate, so they cannot drift apart", "It makes the tools faster", "It hides the scopes"],
      correct: 1,
      explanation: "A test checks that each registered tool's metadata matches the map. One source prevents drift.",
    },
    {
      prompt: "An ops.read token calls search_tickets. What is the result?",
      options: ["The tickets are returned", "Denied at scope, because ops.read does not grant tickets.read", "Denied at TLS", "Allowed for audit only"],
      correct: 1,
      explanation: "Scopes are not hierarchical here. Each capability needs its own grant, which keeps operators from reading tenant data by accident.",
    },
    {
      prompt: "Why does the audit API show only the caller's tenant?",
      options: ["To save disk space", "To keep tenant isolation in the read path as well as the write path", "Because audits are not stored", "It shows every tenant"],
      correct: 1,
      explanation: "Reads are filtered by the verified tenant. Denials before authentication have no tenant and are stored untenanted.",
    },
  ],
  "Failures and operations": [
    {
      prompt: "A read to the downstream ticket system times out once. What does the server do?",
      options: ["Fails immediately", "Retries within a bounded attempt count and the total deadline", "Retries forever", "Sends the caller's token to another system"],
      correct: 1,
      explanation: "Reads are safe to repeat, so they get bounded retries. The total deadline still caps the whole call.",
    },
    {
      prompt: "A write to close a ticket times out. What is reported, and is it retried?",
      options: ["dependency_timeout, retried", "unknown_remote_outcome, not retried", "validation, retried", "success"],
      correct: 1,
      explanation: "The change may already have landed. The server reports an unknown outcome and tells the caller to reconcile by reading.",
    },
    {
      prompt: "The same idempotency key is sent with a different ticket id. What is the response?",
      options: ["The first result is replayed", "A conflict, because a key is bound to one request", "The new ticket is closed", "A rate limit"],
      correct: 1,
      explanation: "Replay is only safe for the same request. Reusing a key for different work is a conflict.",
    },
    {
      prompt: "A client exceeds its request budget. What should it expect?",
      options: ["A 500 error", "A 429 with a Retry-After header", "A silent drop", "A refreshed token"],
      correct: 1,
      explanation: "Rate limiting is an explicit, retryable refusal. The client waits for the Retry-After delay.",
    },
    {
      prompt: "Which of these is safe to use as a metric label?",
      options: ["The raw bearer token", "The gate decision code, such as INSUFFICIENT_SCOPE", "The ticket body", "The subject name in clear text"],
      correct: 1,
      explanation: "Labels must be low-cardinality decision data. Tokens, subjects and ticket text stay out of metrics, spans and logs.",
    },
    {
      prompt: "What does the /health/ready endpoint check?",
      options: ["That the browser is open", "That the database answers a query", "That tokens are valid", "That the UI is built"],
      correct: 1,
      explanation: "Readiness reflects the dependency needed to serve requests. Liveness only says the process is running.",
    },
    {
      prompt: "A stolen token is reported. Which control limits the damage without code changes?",
      options: ["Short token lifetimes and scoped grants, plus revocation at the issuer", "Longer lifetimes", "Sharing the token with the UI", "Turning off the audit trail"],
      correct: 0,
      explanation: "Short lifetimes and narrow scopes cap what a stolen token can do. Revocation at the issuer is a documented production control that this fixture does not implement.",
    },
  ],
};
