import test from "node:test";
import assert from "node:assert/strict";
import { urgentStates, ringHue, yearLabel } from "../src/components/left-panel/recordUtils.ts";

test("story tags, other characters and past injuries stay out of urgent alerts",()=>{
  const tags=["初入斗罗","灵魂誓约·向导同行","同行·云舟冻伤已愈","重伤已愈","未中毒","重伤（已恢复）","中毒免疫","魂力透支","昏迷","昏迷"];
  assert.deepEqual(urgentStates(tags),["魂力透支","昏迷"]);
  assert.equal(tags.length,10);
  assert.deepEqual(urgentStates(),[]);
});
test("ring color honors explicit choices and changes at each age boundary",()=>{
  assert.equal(ringHue("red",350),"red");
  assert.deepEqual([0,99,100,999,1000,9999,10000,99999,100000,999999,1000000].map(n=>ringHue("auto",n)),
    ["auto","white","yellow","yellow","purple","purple","black","black","red","red","gold"]);
});
test("equipment ages never round off a partial ten thousand",()=>{
  assert.equal(yearLabel(0),"");
  assert.equal(yearLabel(20000),"2万年");
  assert.equal(yearLabel(100001),"100,001 年");
});
