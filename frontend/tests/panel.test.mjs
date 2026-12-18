// Run with Node 22.18+ using node --test tests/panel.test.mjs
import test from "node:test";
import assert from "node:assert/strict";
import { choosePanel } from "../src/mods/panel.ts";

const wizard = {id:"wizard", journal: {Status:()=>null, priority:({state})=>state.weight}, props:{state:{weight:30}}};
const swordPanel = {id:"sword", journal:{Status:()=>null,priority:()=>40}};
const legacy = {id:"legacy"};
const diary = {id:"diary", journal:{priority:()=>80}};
test("legacy and companion widgets leave the native card visible",()=>{
  assert.equal(choosePanel([legacy,diary], "").selected,undefined);
});
test("a mage can replace the native card or switch back",()=>{
  assert.equal(choosePanel([wizard],"").selected,wizard);
  assert.equal(choosePanel([wizard],"native").selected,undefined);
});
test("a saved choice takes precedence over automatic order, without sorting the mod list",()=>{
  const all=[wizard,swordPanel,diary];
  assert.equal(choosePanel(all,"").selected,swordPanel);
  assert.equal(choosePanel(all,"wizard").selected,wizard);
  assert.equal(all[0],wizard);
});
test("disabling the chosen mod falls back to an available card",()=>{
  assert.equal(choosePanel([wizard],"sword").selected,wizard);
  assert.equal(choosePanel([],"wizard").selected,undefined);
});
