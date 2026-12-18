import test from "node:test";
import assert from "node:assert/strict";
import { api } from "../src/api/client.ts";
import { createGameStores } from "../src/store/gameStore.ts";

test("backup transfer preserves raw file bytes and never sends an oversized file", async t => {
  const file = new File(['{"text":"青竹"}'], "backup.json");
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, init) => {
    calls.push([url, init.body]);
    return url.endsWith("export") ? new Response(file) : Response.json({ id: 9 });
  });
  const blob = await api.exportSave(4);
  assert.equal(await blob.text(), await file.text());
  assert.deepEqual(await api.importSave(file), { id: 9 });
  await assert.rejects(api.importSave({ size: 64 * 1024 * 1024 + 1 }), /64 MiB/);
  await api.resumeJob({ save_id: 9, message_id: 17 });
  assert.deepEqual(calls, [
    ["/api/campaigns/4/export", undefined],
    ["/api/campaigns/import", file],
    ["/api/campaigns/9/resume/17", undefined],
  ]);
});

test("import adds a copy without starting a new opening or removing the original", async t => {
  const { useGameStore: store } = createGameStores();
  const selected = [];
  store.setState({ currentSaveId: 4, saves: [{ id: 4 }], selectSave: async id => selected.push(id) });
  t.mock.method(api, "importSave", async () => ({ id: 9 }));
  await store.getState().importSave(new File([], "backup.json"));
  assert.deepEqual(selected, [9]);
  assert.deepEqual(store.getState().saves.map(s => s.id), [9, 4]);
});

test("failed imports preserve the selection and propagate the server error", async t => {
  const { useGameStore: store } = createGameStores();
  store.setState({ currentSaveId: 4, saves: [{ id: 4 }] });
  t.mock.method(globalThis, "fetch", async () => Response.json({ detail: "备份损坏" }, { status: 422 }));
  await assert.rejects(store.getState().importSave(new File([], "bad.json")), /备份损坏/);
  assert.equal(store.getState().currentSaveId, 4);
  assert.deepEqual(store.getState().saves, [{ id: 4 }]);
});
