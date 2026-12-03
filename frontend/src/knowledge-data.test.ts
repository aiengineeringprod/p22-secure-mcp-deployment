import { expect, test } from "vitest";
import { glossary, tools, trackNames } from "./knowledge-data";

test("the glossary and tool list are populated and unique", () => {
  expect(glossary.length).toBeGreaterThanOrEqual(15);
  expect(new Set(glossary.map(([term]) => term)).size).toBe(glossary.length);
  expect(tools.length).toBeGreaterThanOrEqual(8);
});

test("quiz track names are unique", () => {
  expect(new Set(trackNames).size).toBe(trackNames.length);
});
