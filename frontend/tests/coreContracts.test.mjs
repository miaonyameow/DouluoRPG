import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/api/client.ts";
import { createGameStores } from "../src/store/gameStore.ts";
import { expectedInitialRingCount, detectAwakeningTimeline } from "../src/components/modals/creator/rules.ts";
import { buildAdventure } from "../src/components/modals/creator/payload.ts";

test("API routes still serialize pagination, MOD ids and settlement bodies", async t => {
  const requests = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    requests.push([url, init.method ?? "GET", init.body && JSON.parse(init.body)]);
    return Response.json({});
  });
  await api.getMessagePage(8, 30, 93);
  await api.runModAction(8, "a/b", "rest", {days: 1});
  await api.settleTurn(8, 93);
  assert.deepEqual(requests, [
    ["/api/saves/8/messages/page?limit=30&before_id=93", "GET", undefined],
    ["/api/saves/8/mods/a%2Fb/action", "POST", {action: "rest", payload: {days: 1}}],
    ["/api/saves/8/turn/settle", "POST", {message_id: 93}],
  ]);
});

test("all narration routes handle split UTF-8 and an unterminated final SSE block", async t => {
  const bytes = new TextEncoder().encode('data: {"type":"delta","content":"剑"}\r\n\r\ndata: {"type":"done"}');
  const urls = [];
  t.mock.method(globalThis, "fetch", async url => {
    urls.push(url);
    return new Response(new ReadableStream({start(c) {
      for (const byte of bytes) c.enqueue(Uint8Array.of(byte));
      c.close();
    }}));
  });
  for (const request of [{content:"走"}, {opening_pitch:"序"}, {message_id:7}]) {
    const events = [];
    await api.streamNarration(3, request, e => events.push(e));
    assert.deepEqual(events, [{type:"delta",content:"剑"}, {type:"done"}]);
  }
  assert.deepEqual(urls, ["turn","opening","rewrite"].map(route => "/api/saves/3/"+route+"/stream"));
});

test("switching one store cannot cancel another store's stream", async t => {
  const a = createGameStores(), b = createGameStores();
  for (const game of [a,b]) game.useGameStore.setState({currentSaveId:1,saves:[{id:1,current_turn:0}]});
  const signals = [];
  t.mock.method(api,"streamNarration",async (_,req,send,signal) => {
    signals.push(signal);
    send({type:"delta",content:req.content});
    await new Promise(resolve => signal.addEventListener("abort",resolve));
  });
  t.mock.method(api,"deleteSave",async () => {});
  const one=a.useGameStore.getState().sendTurn("甲"), two=b.useGameStore.getState().sendTurn("乙");
  await a.useGameStore.getState().removeSave(1);
  assert.deepEqual(signals.map(s => s.aborted), [true,false]);
  assert.equal(b.useNarrationStore.getState().streamingText, "乙");
  await b.useGameStore.getState().removeSave(1);
  await Promise.all([one,two]);
});

test("creator preserves the selected MOD snapshot, trims defaults and clamps resources", () => {
  const draft = {
    era: "douluo_1", saveName:"", charName:" 旅人 ", location:"", currentDate:"", startYear:2637,
    title:"", gender:"", orientation:"", personality:"", appearance:"", background:"", combatStyle:"",
    summaryCard:" 摘要 ", pregameBackstory:"", openingPitch:"", selectedMods:["a"],
    modStates:{a:{slots:[1]}, b:{}}, martialSouls:[{name:" "},{name:"剑"}],
    goldCoins:-3, soulPower:111, innateSoulPower:30, parsedAge:12, computedBirthYear:2625,
  };
  const result = buildAdventure(draft);
  draft.modStates.a.slots[0]=2;
  assert.equal(result.name,"旅人的斗罗之旅");
  assert.equal(result.current_location,"圣魂村");
  assert.deepEqual(result.character.mod_states,{a:{slots:[1]}});
  assert.equal(result.character.gold_coins,0);
  assert.equal(result.character.douluo_state.max_mp,30000);
  assert.equal(result.character.douluo_state.martial_souls.length,1);
  assert.deepEqual([10,11,20,21,100].map(n=>expectedInitialRingCount(n,false)), [0,1,1,2,9]);
  assert.equal(expectedInitialRingCount(40,detectAwakeningTimeline("x","觉醒")),0);
});
