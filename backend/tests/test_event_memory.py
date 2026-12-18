from unittest.mock import patch

from app import db
from app.services import settlement
from app.schemas.character import StateClerkOutput
from app.services.context_recall import agent_memories
from test_stability import GameCase


class ChronicleTests(GameCase):
    def record(self, summary, event, **kw):
        output = StateClerkOutput(stm_summary=summary, event=event, **kw)
        with patch.object(settlement, "run_state_clerk", return_value=output) as clerk:
            self.turn()
        return clerk.call_args.kwargs["save_snapshot"]["未了事项"]

    def test_followup_and_rollback(self):
        self.record("阿铃答应交还玉佩", dict(title="玉佩之约", important=True, people=["阿铃"],
                                                pending=True, consequence="交还玉佩", known_by=["临渊"]))
        item = self.get("memories")[0]
        self.assertTrue(item["event"]["pending"])
        self.assertEqual(item["memory_type"], "LTM")
        threads = self.record("阿铃归还玉佩", dict(resolved_ids=[item["id"], "bad", 999999], boundary="end"))
        self.assertEqual([t["id"] for t in threads], [item["id"]])
        self.assertFalse(any(m["event"]["pending"] for m in self.get("memories")))
        self.assertTrue(next(m for m in self.get("memories") if m["id"] == item["id"])["event"]["resolved"])
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertEqual(self.get("memories"), [item])

    def test_boundary_and_history_dedup(self):
        self.record("石径入口", dict(title="寻路", important=True))
        self.assertFalse(self.get("prompt-preview?user_input=石径")["recalled"])
        with patch("app.services.memory_service.chat_completion") as llm:
            self.record("抵达山顶", dict(title="登顶", boundary="end"))
            llm.assert_not_called()
        item, = self.get("memories")
        self.assertEqual((item["start_turn"],item["end_turn"]), (1,2))
        self.assertTrue(item["event"]["important"])
        self.assertFalse(self.get("prompt-preview?user_input=山顶")["recalled"])
        key = str(item["id"])
        self.c.put(self.path+"memories/"+key, json={"event":{"pending":True}}).raise_for_status()
        item, = self.get("memories")
        self.assertTrue(item["event"]["important"])
        self.assertEqual(len(self.get("memories/"+key+"/sources")), 2)

    def test_long_scene_and_private_scope(self):
        for i in range(7):
            self.record("追踪"+str(i), {"boundary":"continue","known_by":["青羽"]})
        self.assertEqual(len(self.get("memories?memory_type=STM")), 7)
        with patch("app.services.memory_service.chat_completion", return_value="缔结誓约"):
            self.record("契约", {"boundary":"end","known_by":["青羽"]})
        event, = self.get("memories")
        self.assertEqual(event["end_turn"], 8)
        self.record("私下密谈", {"known_by":["青羽"]})
        self.record("旁人经过", {"known_by":["白露"]})
        self.assertEqual(len(self.get("memories")), 3)

    def test_legacy_fact_and_on_demand(self):
        self.post("memories", memory_type="HEM", summary_text="长夜无月").raise_for_status()
        self.post("memories", memory_type="HEM", summary_text="红枫密约", event={"always":False}).raise_for_status()
        p = self.get("prompt-preview?user_input=逛街")
        self.assertIn("长夜无月", p["messages"][0]["content"])
        self.assertNotIn("红枫密约", p["messages"][0]["content"])
        p = self.get("prompt-preview?user_input=红枫密约")
        self.assertEqual(p["messages"][0]["content"].count("红枫密约"),1)

    def test_roles_and_hidden_facts(self):
        private = self.post("memories", memory_type="LTM", summary_text="红枫密约",
                            event={"important":True, "pending":True, "known_by":["青羽"]}).json()
        for n in range(16):
            self.post("memories", memory_type="LTM", summary_text=f"买菜{n}").raise_for_status()
        hidden = self.post("memories", memory_type="HEM", summary_text="寂海秘密").json()
        with db.db_session() as conn:
            conn.execute("UPDATE saves SET fog_of_war=1 WHERE id=?", (self.sid,))
            conn.execute("""INSERT INTO butterfly_logs(save_id,trigger_turn,cause,world_truth,known_by_player)
                          VALUES (?,1,'风暴','寂海秘密',0)""", (self.sid,))
            def ids(role):
                return [m["id"] for m in agent_memories(conn,self.sid,role,"追查红枫密约与寂海秘密")]
            for role in ["world","director","clerk","critique"]:
                self.assertIn(private["id"],ids(role))
            for role in ["danmaku","divine"]:
                self.assertNotIn(private["id"],ids(role))
            for role in ["danmaku","clerk","critique"]:
                self.assertNotIn(hidden["id"],ids(role))
        self.assertNotIn(hidden["id"],[m["id"] for m in self.get("memories")])
        url = self.path+"memories/"+str(hidden["id"])
        self.assertEqual(self.c.put(url,json={"event":{"important":True}}).status_code,404)
        self.assertEqual(self.c.delete(url).status_code,404)

    def test_bad_metadata_and_quest_boundary(self):
        self.record("接任务", None)
        self.record("完成任务", {"important":"false","people":[3,"阿铃","阿铃"]},
                    quests_upsert=[{"title":"寻药","status":"completed"}])
        item, = self.get("memories")
        self.assertTrue(item["event"]["important"])
        self.assertEqual(item["event"]["people"], ["阿铃"])
        with db.db_session() as conn:
            conn.execute("UPDATE memory_summaries SET event_json='broken' WHERE id=?", (item["id"],))
        self.assertEqual(self.get("memories")[0]["event"]["title"],"")


    def test_unoffered_ids_and_cross_save_recall(self):
        # Even a valid ID must not be closed if the clerk never saw the entry.
        secret = self.post("memories", memory_type="LTM", summary_text="青铜铸剑密录"*200,
                           event={"pending":True}).json()
        sent = self.record("随意闲谈", {"resolved_ids":[secret["id"]]})
        self.assertEqual(sent, [])
        self.assertTrue(self.get("memories?memory_type=LTM")[0]["event"]["pending"])
        self.create()
        with db.db_session() as conn:
            self.assertEqual(agent_memories(conn, self.sid, "world", "青铜铸剑密录"), [])

    def test_location_changes_do_not_mix_scenes(self):
        self.record("离开小镇", {})
        self.record("来到渔港", {}, current_location="渔港")
        self.record("海上起雾", {"boundary":"end"})
        self.assertEqual(len(self.get("memories")), 3)
        self.assertEqual(self.get("memories?memory_type=STM"), [])

