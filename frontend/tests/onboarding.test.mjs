import test from "node:test";
import assert from "node:assert/strict";
import { draftValue, readDraft, storeDraft, modelsReady } from "../src/components/modals/creator/localDraft.ts";

test("draft survives reload, rejects invalid steps and can be discarded", () => {
  const data = new Map();
  Object.defineProperty(globalThis, "localStorage", {configurable:true, value:{
    setItem:(k,v)=>data.set(k,v), getItem:k=>data.get(k), removeItem:k=>data.delete(k)
  }});
  try {
    assert.ok(storeDraft({step:3, charName:"青", modStates:{a:{x:1}}}));
    assert.equal(readDraft().charName, "青");
    assert.equal(draftValue(readDraft(),"step",1),3);
    assert.equal(draftValue({step:7},"step",1),1);
    storeDraft();
    assert.deepEqual(readDraft(),{});
  } finally {delete globalThis.localStorage;}
});
test("opening requires usable narration and clerk profiles",()=>{
  const p={enabled:true,model_name:"test",has_api_key:true};
  assert.equal(modelsReady([]),false);
  assert.equal(modelsReady([{...p,role:"default"}]),true);
  assert.equal(modelsReady([{...p,role:"narrator"}]),false);
  assert.equal(modelsReady(["narrator","state_clerk"].map(role=>({...p,role}))),true);
});
