import test from "node:test";
import assert from "node:assert/strict";
import { turnStart, jumpDirection } from "../src/components/center-stage/turnReading.ts";

test("short turns scroll into view, then long turns stop at the heading", () => {
  assert.deepEqual([100,250,500,2200].map(max=>turnStart(400,max)), [100,250,388,388]);
  assert.equal(turnStart(5,500),0);
});

test("the opening turn aligns within the room left by the fixed scene header", () => {
  assert.equal(turnStart(125,80),80);
  assert.equal(turnStart(125,900),113);
  assert.equal(turnStart(0,0),0);
});

test("navigation points towards the latest heading and disappears when it is visible", () => {
  assert.equal(jumpDirection(650,32,400),"down");
  assert.equal(jumpDirection(20,32,400),null);
  assert.equal(jumpDirection(-14,32,400),null);
  assert.equal(jumpDirection(-200,32,400),"up");
});
