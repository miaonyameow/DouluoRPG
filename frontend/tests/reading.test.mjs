import test from "node:test";
import assert from "node:assert/strict";
import {recap,excerpt} from "../src/components/center-stage/reading.ts";
test("recap excludes hidden facts and future memories",()=>{
 const memories=[{id:1,end_turn:1},{id:2,end_turn:2,event:{pending:true}},{id:3,end_turn:3,memory_type:"HEM"},
  {id:4,end_turn:4,event:{known_by:["NPC"]}},{id:5,end_turn:9}];
 const r=recap({current_turn:5,quests:[]},memories);
 assert.deepEqual(r.recent.map(m=>m.id),[1]);
 assert.deepEqual(r.pending.map(m=>m.id),[2]);
});
test("excerpts only use the selected passage",()=>{
 assert.equal(excerpt("一剑穿云"," 剑 "),"剑");
 assert.equal(excerpt("一剑穿云","陌生文字"),"一剑穿云");
});
