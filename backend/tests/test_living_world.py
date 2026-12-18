import json
from unittest.mock import patch

from app import db
from app.routers import chat
from app.services import settlement
from app.schemas.character import StateClerkOutput
from app.services.world_news import delay
from test_stability import GameCase


class LivingWorld(GameCase):
    def setUp(self):
        super().setUp()
        self.create(current_location="青石城", current_date="斗罗历2637年6月1日",
                    initial_npcs=[{"name": "小林"}, {"name": "阿海"}, {"name": "陌生人", "known_by_player": False}])
        with db.db_session() as con:
            con.execute("UPDATE npcs SET current_location='青石城' WHERE name='小林' AND save_id=?", (self.sid,))
            con.execute("UPDATE npcs SET current_location='山海镇' WHERE name='阿海' AND save_id=?", (self.sid,))
        self.ids = {r["name"]: r["id"] for r in self.get("state")["npcs"]}

    def mind(self, name="小林"):
        return self.get(f"npcs/{self.ids[name]}/mind")

    def tick(self, days, **result):
        with patch("app.services.world_simulator.chat_completion", return_value=json.dumps(result, ensure_ascii=False)):
            r = self.post("world-tick", advance_days=days)
        self.assertEqual(r.status_code, 200, r.text[:200])
        return r.json()

    def test_scene_evidence_and_isolation(self):
        quote = "小林亲眼看见信封上有一道红印。"
        async def narrator(*args, **kw):
            yield "content", quote + "远方的阿海正在收网。"
            yield "finish", "stop"
        insights = [
            dict(name="小林", kind="witnessed", fact="红印", evidence=quote),
            dict(name="小林", kind="heard", fact="红印", evidence=quote),
            dict(name="小林", kind="inferred", fact="捏造", evidence="小林凭空推断"),
            dict(name="阿海", kind="witnessed", fact="红印", evidence="远方的阿海正在收网。"),
            dict(name="阿海", kind="heard", fact="错配", evidence=quote),
            dict(name="小林", kind="bad", fact="格式错误", evidence=quote),
        ]
        with patch.object(chat, "stream_chat_events", narrator), patch.object(
                settlement, "run_state_clerk", return_value=StateClerkOutput(npc_insights=insights)):
            res = self.post("turn/stream", content="检查信封")
            self.assertIn("assistant_message_id", res.text)
            self.finish(self.get("messages")[-1]["id"])
        self.assertEqual([(k["kind"], k["fact"]) for k in self.mind()["knowledge"]], [("witnessed", "红印")])
        self.assertFalse(self.mind("阿海")["knowledge"])
        self.assertIn("[亲历 #1] 红印", self.get("prompt-preview?user_input=小林")["layers"][3]["content"])
        self.assertNotIn("knowledge", str(self.get("state")))
        self.assertEqual(self.c.get(self.path+f"npcs/{self.ids['陌生人']}/mind").status_code, 404)
        self.create()
        self.assertEqual(self.c.get(self.path+f"npcs/{self.ids['小林']}/mind").status_code, 404)

    def test_gm_edit_and_stale_revision(self):
        url = self.path + f"npcs/{self.ids['小林']}/mind"
        edit = dict(revision=self.mind()["revision"], goal="寻访旧友", steps=[dict(activity="备船", days=2)],
                    kind="unknown", fact="暗号")
        first = self.c.put(url, json=edit)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.c.put(url, json=edit).status_code, 409)
        self.assertIn("[未知 #0] 暗号", self.get("prompt-preview")["layers"][3]["content"])
        edit.update(revision=first.json()["revision"], kind="inferred")
        self.assertEqual(self.c.put(url, json=edit).json()["knowledge"][0]["kind"], "inferred")
        self.assertEqual(len(self.mind()["knowledge"]), 1)

    def test_plans_relationships_and_clock(self):
        plan = dict(name="阿海", goal="渡河", steps=[dict(activity="备船", days=2), dict(activity="启航", days=3)],
                    tie=dict(target="小林", relation="同盟", note="共同采购"),
                    fact="后台秘密", kind="witnessed")
        self.tick(0, npc_plans=[plan], faction_dynamics=[
            dict(faction="行会", counterpart="商团", interest="渡口", stance="合作", summary="共同出资")])
        self.assertEqual(self.mind("阿海")["ties"][0]["target"], "小林")
        self.assertFalse(self.mind()["ties"])
        self.assertNotIn("后台秘密", str(self.mind("阿海")))
        self.assertEqual(self.get("director")["faction_dynamics"][0]["interest"], "渡口")
        result = self.tick(2, new_date="斗罗历9999年1月1日", npc_plans=[plan])
        self.assertEqual(result["new_date"], "斗罗历2637年6月3日")
        self.assertEqual(self.mind("阿海")["elapsed"], 2)
        self.assertIn("已投入2天进行「备船」", str(self.mind("阿海")["knowledge"]))
        self.assertEqual(next(n for n in self.get("state")["npcs"] if n["name"]=="阿海")["current_activity"], "启航")
        self.tick(1, npc_movements=[dict(name="阿海", life_status="dead")])
        self.tick(20)
        self.assertEqual(self.mind("阿海")["elapsed"], 2)

    def test_remote_news_and_rollback(self):
        self.assertEqual(delay("青石城", "青石城码头"), 1)
        self.tick(0, butterflies=[dict(cause="隐秘诱因", world_truth="幕后改约", location="山海镇",
                                      rumor_text="码头有人收购旧船", known_by_player=False)])
        self.assertNotIn("隐秘诱因", str(self.get("director")))
        self.assertNotIn("码头有人收购旧船", str(self.get("director")))
        self.assertNotIn("旧船", str(self.get("state")["save"]["rumors"]))
        self.assertNotIn("旧船", str(self.mind()))
        self.assertIn("旧船", str(self.mind("阿海")))
        self.turn()
        self.tick(2)
        self.assertNotIn("旧船", str(self.mind()))
        self.tick(1)
        self.assertEqual(self.mind()["knowledge"][0]["kind"], "heard")
        self.assertNotIn("幕后改约", str(self.mind()))
        self.assertIn("旧船", str(self.get("state")["save"]["rumors"]))
        self.turn()
        self.post("rollback", target_turn=1).raise_for_status()
        self.assertNotIn("旧船", str(self.mind()))
        self.assertNotIn("旧船", str(self.get("state")["save"]["rumors"]))
        self.tick(3)
        self.assertEqual(sum("旧船" in k["fact"] for k in self.mind()["knowledge"]), 1)

    def test_causality_and_reversed_batch(self):
        events = {e["event_key"]: e for e in self.get("director")["world_events"]}
        first = events["d1_01_awakening_noding"]
        minor = events["d1_m01"]
        future = events["d1_02_shrek_enrollment"]
        self.tick(1, event_updates=[dict(event_id=minor["id"], status="canon"),
                                   dict(event_id=first["id"], status="diverged", actual_outcome="未入学"),
                                   dict(event_id=future["id"], status="canon")])
        self.tick(365, event_updates=[dict(event_id=first["id"], status="canon")])
        events = {e["event_key"]: e for e in self.get("director")["world_events"]}
        self.assertEqual(events[first["event_key"]]["status"], "diverged")
        self.assertEqual(events["d1_03_eight_spider_lances"]["dependency_state"], "waiting")
        self.assertEqual(events["d1_03_eight_spider_lances"]["status"], "pending")
        for key in ("d1_m01", "d1_02_shrek_enrollment"):
            self.assertEqual(events[key]["status"], "pending")
            self.assertEqual(events[key]["dependency_state"], "disrupted")
        self.assertEqual(sum(e["dependency_state"] == "disrupted" for e in events.values()), 8)
        self.assertIn("不可照搬", self.get("prompt-preview")["layers"][3]["content"])
        self.tick(0, event_updates=[dict(event_id=minor["id"], status="cancelled")])
        self.assertEqual(next(e for e in self.get("director")["world_events"] if e["id"] == minor["id"])["status"], "cancelled")

    def test_due_date_and_undisturbed_progress(self):
        events = {e["event_key"]: e for e in self.get("director")["world_events"]}
        self.tick(0, event_updates=[dict(event_id=events["d1_m03"]["id"], status="canon")])
        self.assertFalse(any(e["status"] == "canon" for e in self.get("director")["world_events"]))
        self.post("memories", memory_type="LTM", summary_text="小舞 八蛛矛 冰火两仪眼").raise_for_status()
        self.post("world-tick", advance_days=120).raise_for_status()
        events = {e["event_key"]: e for e in self.get("director")["world_events"]}
        self.assertEqual(events["d1_m03"]["status"], "canon")
        self.assertEqual(events["d1_m05"]["status"], "pending")
        self.assertFalse(any(e["status"] == "diverged" for e in events.values()))

    def test_pulse_private_cause_and_remote_report(self):
        self.tick(0, butterflies=[dict(cause="经手人", world_truth="不可泄露", location="山海镇", rumor_text="延时消息")])
        async def agent(role, messages, **kwargs):
            self.assertNotIn("经手人", str(messages))
            self.assertNotIn("延时消息", str(messages))
            return json.dumps(dict(rumors=[dict(title="涨潮", content="渡口封闭", location="山海镇")]))
        with patch("app.services.world_simulator.chat_completion", agent):
            r = self.post("world-pulse")
        self.assertFalse(r.json()["used_fallback"])
        self.assertNotIn("渡口封闭", r.text)
        self.assertNotIn("渡口封闭", str(self.mind()))
        self.assertIn("渡口封闭", str(self.mind("阿海")))

    def test_focused_world_change_and_conflict(self):
        events = {e["event_key"]: e for e in self.get("director")["world_events"]}
        self.tick(0, event_updates=[dict(event_id=events["d1_01_awakening_noding"]["id"], status="cancelled")])
        focus = events["d1_m03"]["id"]
        payload = dict(focus_event_id=focus, advance_days=0, major_event_note="七舍改为校外互助会")
        res = self.post("world-tick", **payload)
        self.assertEqual(res.status_code, 200, res.text[:250])
        self.assertEqual([(e["id"], e["status"]) for e in res.json()["updated_events"]], [(focus, "diverged")])
        self.assertIn("校外互助会", self.get("prompt-preview")["layers"][0]["content"])
        self.assertEqual(self.post("world-tick", **payload).status_code, 409)
        self.create()
        self.assertEqual(self.post("world-tick", **payload).status_code, 409)

    def test_pulse_does_not_accelerate_schedule(self):
        with db.db_session() as con:
            con.execute("UPDATE npcs SET is_favorite=1 WHERE save_id=? AND name='阿海'", (self.sid,))
        self.post("world-pulse").raise_for_status()
        self.assertTrue(self.mind("阿海")["steps"])
        self.post("world-pulse").raise_for_status()
        self.assertEqual(self.mind("阿海")["elapsed"], 0)
        with patch.object(settlement, "run_state_clerk", return_value=StateClerkOutput(current_date="斗罗历2637年6月3日")):
            self.turn()
        self.assertEqual(self.mind("阿海")["elapsed"], 2)

    def test_seed_dependencies_resolve_in_each_era(self):
        for era, year in [("douluo_1",2637), ("douluo_2",12650), ("douluo_3",22650)]:
            self.create(era=era, start_year=year, current_date=f"斗罗历{year}年6月")
            state = self.get("director")
            self.assertTrue(any(e["dependency_state"] == "waiting" for e in state["world_events"]))
            self.assertFalse(any("缺少" in e["dependency_reason"] for e in state["world_events"]))
