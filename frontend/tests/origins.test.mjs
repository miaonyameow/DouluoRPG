import test from "node:test";
import assert from "node:assert/strict";
import {defaultOrigin, eligible, roll, startCard, randomName} from "../src/components/modals/creator/origins.ts";

const pool = ["C","A","S"].map((quality_grade,i)=>({id:String(i), name:"武魂"+i,quality_grade,era_tags:i?[]:["douluo_2"],attributes:[]}));
test("destiny is stable after reload, constrained by era, and does not add a ring",()=>{
 const choices=eligible(pool,"douluo_1");
 assert.equal(choices.length,2);
 for(let seed=1;seed<=100;seed++){
   const origin={...defaultOrigin,seed};
   const a=roll(origin,choices);
   assert.deepEqual(a,roll(structuredClone(origin),choices));
   assert.ok(a.power>=1 && a.power<=10);
   const card=startCard("fate",origin,choices);
   assert.equal(card.character.profile.age,6);
   assert.equal(card.character.douluo_state.martial_souls[0].rings.length,0);
   assert.ok(card.opening_pitch.includes(a.soul.name));
 }
});
test("standard start preserves chosen soul, story choice, era and character details",()=>{
 const card=startCard("standard",{...defaultOrigin,era:"douluo_2",name:randomName(),goal:1,soul:"1",choice:"追上失主"},pool);
 assert.equal(card.character.name.length,3);
 assert.equal(card.character.douluo_state.martial_souls[0].name,"武魂1");
 assert.match(card.character.profile.background,/学院/);
 assert.equal(card.start_year,12650);
 assert.match(card.opening_pitch,/追上失主/);
 assert.equal(startCard("quick",defaultOrigin,pool).character.profile.age,12);
});
