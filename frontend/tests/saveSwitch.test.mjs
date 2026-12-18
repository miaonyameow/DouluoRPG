import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/api/client.ts";
import { useGameStore } from "../src/store/gameStore.ts";

const state = useGameStore.getState;
const director = id => ({ save_id: id, outline: { player_goal: "goal " + id } });

async function setup(t) {
  useGameStore.setState({ ...useGameStore.getInitialState(), saves: [{id: 1}, {id: 2}] });
  t.mock.method(api, "getSaveState", async id => ({save: {id}, character: {name: "hero " + id}, npcs: []}));
  t.mock.method(api, "getMessagePage", async () => ({messages: [], has_more: false}));
  t.mock.method(api, "listMemories", async () => []);
  t.mock.method(api, "getDirectorState", async id => director(id));
  await state().selectSave(1);
}

test("late director refresh cannot populate another save", async t => {
  await setup(t);
  const delayed = Promise.withResolvers();
  api.getDirectorState.mock.mockImplementationOnce(() => delayed.promise);
  const old = state().refreshDirector();
  await state().selectSave(2);
  delayed.resolve(director(1));
  await old;
  assert.deepEqual(state().directorState, director(2));
});

test("A to B to A discards an older settings response", async t => {
  await setup(t);
  const delayed = Promise.withResolvers();
  t.mock.method(api, "patchSaveSettings", () => delayed.promise);
  const old = state().setDivineWatchEnabled(false);
  await state().selectSave(2);
  await state().selectSave(1);
  delayed.resolve({id: 1, name: "outdated"});
  await old;
  assert.deepEqual(state().saves[0], {id: 1});
  assert.deepEqual(state().directorState, director(1));
});

test("old world tick failure cannot unlock a new tick or display an error", async t => {
  await setup(t);
  const old = Promise.withResolvers();
  const next = Promise.withResolvers();
  t.mock.method(api, "runWorldTick", id => id === 1 ? old.promise : next.promise);
  const a = state().triggerWorldTick({});
  await state().selectSave(2);
  assert.equal(state().isWorldTicking, false);
  const b = state().triggerWorldTick({});
  old.reject(new Error("save 1"));
  await a;
  assert.equal(state().isWorldTicking, true);
  assert.equal(state().error, null);
  next.resolve({state: director(2), summary: "done"});
  await b;
  assert.equal(state().isWorldTicking, false);
  assert.deepEqual(state().settleWarnings, ["done"]);
});

test("a rejected stream restores the draft and skips settlement", async t => {
  await setup(t);
  t.mock.method(api, "streamNarration", async (_, request, send) => {
    send({type: "delta", content: "fragment"});
    send({type: "error", message: "incomplete"});
  });
  t.mock.method(api, "settleTurn", async () => {});
  state().setDraftInput("");
  await state().sendTurn("go");
  assert.equal(api.settleTurn.mock.callCount(), 0);
  assert.equal(state().draftInput, "go");
  assert.equal(state().error, "incomplete");
  assert.deepEqual(state().messages, []);
  assert.equal(state().isStreaming, false);
});

test("a stale GM editor cannot write to the newly selected save", async t => {
  await setup(t);
  t.mock.method(api, "gmPatchState", async () => {});
  await state().selectSave(2);
  await assert.rejects(state().applyGmPatch(1, {expected_revision: 3, gold_coins: 42}), /存档已切换/);
  assert.equal(api.gmPatchState.mock.callCount(), 0);
});

test("a failed follow-up after commit displays the confirmed state", async t => {
  await setup(t);
  t.mock.method(api, "settleTurn", async () => { throw new Error("lost response"); });
  api.getMessagePage.mock.mockImplementationOnce(async () => ({
    messages: [{ id: 7, state_status: "done" }], has_more: false,
  }));
  await state().settleMessage(7);
  assert.equal(state().error, null);
  assert.equal(state().isSettling, false);
  assert.match(state().settleWarnings[0], /已结算/);
});

test("a late refresh cannot overwrite a newer director outline in the same save", async t => {
  await setup(t);
  const delayed = Promise.withResolvers();
  api.getDirectorState.mock.mockImplementationOnce(() => delayed.promise);
  const old = state().refreshDirector();
  const updated = {save_id: 1, outline: { player_goal: "new" }};
  t.mock.method(api, "updateDirectorState", async () => updated);
  await state().saveDirectorConfig({player_goal: "new"});
  delayed.resolve(director(1));
  await old;
  assert.deepEqual(state().directorState, updated);
});
