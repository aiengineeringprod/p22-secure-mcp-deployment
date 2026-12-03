import { describe, expect, test } from "vitest";
import { classify, parseArguments } from "./jsonrpc";

describe("tool console parsing and classification", () => {
  test("arguments must be a JSON object", () => {
    expect(parseArguments('{"limit": 2}').ok).toBe(true);
    expect(parseArguments("[1]").ok).toBe(false);
    expect(parseArguments("{oops").ok).toBe(false);
  });

  test("a gate refusal is a transport error, not a tool result", () => {
    expect(classify(403, null).kind).toBe("transport_error");
    expect(classify(401, null).code).toBe("401");
  });

  test("a tool error keeps its taxonomy code and retry flag", () => {
    const result = classify(200, {
      jsonrpc: "2.0",
      id: 1,
      result: { content: [], isError: true, structuredContent: { error: { code: "authorization", message: "no", retryable: false } } },
    });
    expect(result).toMatchObject({ kind: "tool_error", code: "authorization", retryable: false });
  });

  test("a successful call is classified as success", () => {
    expect(classify(200, { jsonrpc: "2.0", id: 2, result: { isError: false } }).kind).toBe("success");
  });
});
