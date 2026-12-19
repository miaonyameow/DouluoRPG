import { test } from "node:test";
import assert from "node:assert/strict";
import { resolvePlan, serializePlan } from "../src/mods/plan.ts";

const a = { id: "a", name: "A", version: "1.0.0", conflicts_with: [], default_state: { hidden: true } };
const b = { ...a, id: "b", name: "B", requires: { a: "1.0.0" } };
test("plans share IDs and versions only, in host dependency order", () => {
  const raw = serializePlan([b, a]);
  assert.deepEqual(JSON.parse(raw).mods[0], { id: "b", version: b.version });
  assert.deepEqual(resolvePlan(raw, [a, b], "era").ordered, [a, b]);
});
test("plans reject incompatible selections before mutating a draft", () => {
  for (const list of [[b], [a, a], [{ ...a, version: "1.0.1" }], [{ ...a, id: "foreign" }]]) {
    assert.throws(() => resolvePlan(serializePlan(list), [a, b], "era"));
  }
  const raw = serializePlan([a, b]);
  assert.throws(() => resolvePlan(raw, [{ ...a, conflicts_with: ["b"] }, b], "era"));
  assert.throws(() => resolvePlan(raw, [a, { ...b, era_scope: ["other"] }], "era"));
  assert.equal(resolvePlan(raw, [a, { ...b, soft_conflicts_with: ["a"] }], "era").warnings.length, 1);
});
