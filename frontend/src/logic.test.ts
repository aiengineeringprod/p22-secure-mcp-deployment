import { describe, expect, test } from "vitest";
import { animationPlan, headline, matchesExpectation, scenarios, stageRows, STAGE_ORDER } from "./logic";
import type { GateTrace } from "./types";

const allowTrace: GateTrace = {
  outcome: "allow",
  denied_at: null,
  policy_version: "test",
  stages: STAGE_ORDER.map((name) => ({ name, decision: "allow", code: null, http_status: null, reason: "ok" })),
};

const scopeDeny: GateTrace = {
  outcome: "deny",
  denied_at: "scope",
  policy_version: "test",
  stages: [
    { name: "tls", decision: "allow", code: null, http_status: null, reason: "ok" },
    { name: "origin", decision: "allow", code: null, http_status: null, reason: "ok" },
    { name: "rate", decision: "allow", code: null, http_status: null, reason: "ok" },
    { name: "token", decision: "allow", code: null, http_status: null, reason: "ok" },
    { name: "scope", decision: "deny", code: "INSUFFICIENT_SCOPE", http_status: 403, reason: "Token lacks tickets.write" },
  ],
};

describe("request path", () => {
  test("stage rows follow the documented order and mark absent stages as skipped", () => {
    const rows = stageRows(scopeDeny);
    expect(rows.map((row) => row.name)).toEqual(["tls", "origin", "rate", "token", "scope", "tool"]);
    expect(rows[4].state).toBe("deny");
    expect(rows[5].state).toBe("skipped");
    expect(rows[5].reason).toContain("Not reached");
  });

  test("the animation stops at the denying stage and visits every stage on allow", () => {
    expect(animationPlan(stageRows(scopeDeny))).toEqual([0, 1, 2, 3, 4]);
    expect(animationPlan(stageRows(allowTrace))).toEqual([0, 1, 2, 3, 4, 5]);
  });

  test("headlines name the denying stage, its HTTP status and taxonomy code", () => {
    expect(headline(scopeDeny)).toBe("Denied at Scope, HTTP 403 (INSUFFICIENT_SCOPE).");
    expect(headline(allowTrace)).toBe("Allowed: the request reached the tool.");
  });

  test("every scenario has a unique id, a known tool and an expectation", () => {
    const ids = new Set(scenarios.map((scenario) => scenario.id));
    expect(ids.size).toBe(scenarios.length);
    expect(scenarios.length).toBeGreaterThanOrEqual(8);
    for (const scenario of scenarios) {
      expect(["search_tickets", "get_ticket", "close_ticket"]).toContain(scenario.tool);
      expect(["allow", "deny"]).toContain(scenario.expect);
    }
  });

  test("a scenario matches the server's answer only when the outcome agrees", () => {
    const reader = scenarios.find((scenario) => scenario.id === "reader-close")!;
    expect(matchesExpectation(reader, scopeDeny)).toBe(true);
    expect(matchesExpectation(reader, allowTrace)).toBe(false);
  });
});
