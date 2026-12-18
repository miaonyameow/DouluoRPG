import test from "node:test";
import assert from "node:assert/strict";
import { indexTurns } from "../src/components/right-drawer/indexTurns.ts";

const history = [
  {id: 1, turn_index: 1, role: "assistant", content: "晨雾散去，露出了古桥。"},
  {id: 2, turn_index: 2, role: "user", content: "检查石刻"},
  {id: 3, turn_index: 2, role: "assistant", content: "桥上刻着两行文字。"},
  {id: 4, turn_index: 12, role: "assistant", content: "古桥的另一端通往山谷。"},
  {id: 5, turn_index: 13, role: "user", content: "待生成的行动"},
];

test("contents link only to narration, newest first, without changing the conversation", () => {
  const list=indexTurns(history," ");
  assert.deepEqual(list.map(t=>t.id),[4,3,1]);
  assert.equal(list[1].excerpt,"检查石刻");
  assert.equal(history[0].id,1);
});

test("find a turn by player action or the relevant passage", () => {
  assert.equal(indexTurns(history,"石刻")[0].id,3);
  assert.equal(indexTurns(history,"两行")[0].excerpt,history[2].content);
  assert.deepEqual(indexTurns(history,"古桥").map(t=>t.turn),[12,1]);
  assert.deepEqual(indexTurns(history,"待生成"),[]);
});

test("numerical searches match just that turn", () => {
  for (const query of ["2"," #2 "]) assert.deepEqual(indexTurns(history,query).map(t=>t.id),[3]);
  assert.deepEqual(indexTurns(history,"#22"),[]);
});
