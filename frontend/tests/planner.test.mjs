import test from "node:test";
import assert from "node:assert/strict";
import { restored, planCommand } from "../src/components/center-stage/planner.ts";

test("weekly templates handle invalid and unavailable storage", (t) => {
  const descriptor = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
  t.after(() => {
    if (descriptor) Object.defineProperty(globalThis, "localStorage", descriptor);
    else delete globalThis.localStorage;
  });
  for (const value of [null, "修", "修课技修体修错", "课课修修体技休"]) {
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      value: { getItem: () => value },
    });
    assert.equal(restored(), value === "课课修修体技休" ? value : "修课技修体修休");
  }
  Object.defineProperty(globalThis, "localStorage", {
    configurable: true,
    get() {
      throw Error("denied");
    },
  });
  assert.equal(planCommand(30, restored()), "【生活计划】｜30｜修课技修体修休");
});
