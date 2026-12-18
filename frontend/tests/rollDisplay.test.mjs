import test from "node:test";
import assert from "node:assert/strict";
import {visibleRoll} from "../src/components/center-stage/rollDisplay.ts";
test("novel and immersive settings redact dice without changing records",()=>{
  const text="天命骰 · 精神 D20 [20] → 21 / DC 15 · 卓越成功";
  assert.equal(visibleRoll(text,"透明"),text);
  assert.equal(visibleRoll(text,"沉浸"),"天命骰 · 卓越成功");
  assert.equal(visibleRoll(text,"小说"),"");
  assert.equal(visibleRoll("天命点 · 2","透明"),"");
});
