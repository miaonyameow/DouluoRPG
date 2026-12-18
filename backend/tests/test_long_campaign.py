import json
from unittest.mock import patch

from app import db
from app.services.llm_router import reserve_output
from app.services.worldbook_engine import estimate_tokens
from test_stability import GameCase


class LongCampaign(GameCase):
    def settings(self, role="default", **params):
        with db.db_session() as con:
            con.execute("""INSERT INTO api_profiles(role, extra_params_json) VALUES(?,?)
                           ON CONFLICT(role) DO UPDATE SET extra_params_json=excluded.extra_params_json""",
                        (role, json.dumps(params)))

    def seed(self, turns):
        with db.db_session() as con:
            con.execute("UPDATE saves SET current_turn=? WHERE id=?", (turns, self.sid))
            con.executemany("""INSERT INTO messages(save_id,turn_index,role,content,cot_log)
                               VALUES (?,?,?,?,?)""",
                            ((self.sid, i, role, text, log) for i in range(1, turns+1)
                             for role, text, log in (("user", "去"*20, ""), ("assistant", "记"*1500, "思"*350))))
            con.executemany("""INSERT INTO memory_summaries(save_id,start_turn,end_turn,summary_text)
                               VALUES (?,?,?,?)""",
                            ((self.sid, i-6, i, ("红枫密约" if i == 7 else f"{i:04}") + "忆"*196)
                             for i in range(7, turns+1, 7)))

    def test_500_turn_budget_and_recall(self):
        self.seed(500)
        self.post("memories", memory_type="HEM", summary_text="不可逆约定").raise_for_status()
        with db.db_session() as con:
            con.executemany("INSERT INTO npcs(save_id,name,known_by_player) VALUES(?,?,?)",
                            [(self.sid, "阿铃", 1), (self.sid, "未见人物", 0)]
                            + [(self.sid, f"同学{n}", 1) for n in range(160)])
        self.settings(history_turns=60, context_window=20000, max_tokens=4000)
        self.settings("narrator", memory_token_budget=500, worldbook_token_budget=1400)
        p = self.get("prompt-preview?user_input=向阿铃追问红枫密约")
        self.assertEqual(p["input_budget"], 16000)
        self.assertEqual(p["memory_budget"], 500)
        self.assertEqual(p["layers"][2]["meta"]["token_budget"], 1400)
        self.assertLessEqual(p["layers"][2]["estimated_tokens"], 1400)
        self.assertLessEqual(p["total_estimated_tokens"], 16000)
        self.assertEqual(p["messages"][-1]["content"], "向阿铃追问红枫密约")
        self.assertGreater(p["omitted_npcs"], 0)
        self.assertIn("阿铃", p["layers"][3]["content"])
        self.assertNotIn("未见人物", p["layers"][3]["content"])
        self.assertEqual(p["messages"][0]["content"].count("不可逆约定"), 1)
        self.assertIn("红枫密约", p["recalled"][0]["text"])
        self.assertNotIn("思思思", str(p["messages"]))
        self.assertGreater(p["history_turns_included"], 0)
        self.assertEqual([m["role"] for m in p["messages"][1:-1]],
                         ["user", "assistant"] * p["history_turns_included"])
        self.assertLessEqual(sum(estimate_tokens(m["content"]) for m in p["messages"]), 16000)
        self.assertEqual(p, self.get("prompt-preview?user_input=向阿铃追问红枫密约"))
        self.settings("narrator", memory_token_budget=0)
        p = self.get("prompt-preview?user_input=红枫密约")
        self.assertFalse(p["recalled"])
        self.assertIn("不可逆约定", p["messages"][0]["content"])

    def test_pagination_and_log_edit(self):
        self.seed(47)
        full = self.get("messages")
        page = self.get("messages/page")
        ids = []
        while True:
            items = page["messages"]
            self.assertLessEqual(len(items), 32)
            self.assertFalse(any(m["cot_log"] for m in items))
            self.assertEqual(items[-1]["cot_length"], 350)
            ids = [m["id"] for m in items] + ids
            if not page["has_more"]:
                break
            page = self.get(f"messages/page?before_id={ids[0]}")
        self.assertEqual(ids, [m["id"] for m in full])
        endpoint = f"messages/{ids[1]}"
        self.assertEqual(self.get(endpoint), full[1])
        self.c.patch(self.path + endpoint, json={"content": "新版正文"}).raise_for_status()
        self.assertEqual(self.get(endpoint)["cot_log"], "思"*350)
        self.create()
        self.assertEqual(self.c.get(self.path+endpoint).status_code, 404)
        self.assertEqual(self.get("messages/page")["messages"], [])

    def test_archived_notes_and_correction(self):
        for i in range(1, 8):
            self.post("memories", memory_type="STM", start_turn=i, end_turn=i,
                      summary_text="河畔旧钟" if i == 3 else "赶路").raise_for_status()
        with patch("app.services.memory_service.chat_completion", return_value="一行人抵达小镇"):
            mem = self.post("memories/compact").json()["created_ltm"]
        source_url = f"memories/{mem['id']}/sources"
        self.assertTrue(mem["has_sources"])
        self.assertEqual(self.get(source_url)[2]["summary_text"], "河畔旧钟")
        self.assertTrue(self.get("prompt-preview?user_input=第3回合")["recalled"][0]["from_archive"])
        p = self.get("prompt-preview?user_input=找河畔旧钟")
        self.assertTrue(p["recalled"][0]["from_archive"])
        self.assertEqual(p["recalled"][0]["start_turn"], 3)
        self.assertIn("河畔旧钟", p["messages"][0]["content"])
        self.c.put(self.path + f"memories/{mem['id']}", json={"summary_text": "改为避雨"}).raise_for_status()
        self.assertEqual(self.get(source_url), [])
        self.assertNotIn("河畔旧钟", self.get("prompt-preview?user_input=河畔旧钟")["messages"][0]["content"])

    def test_offline_and_rollback(self):
        for i in range(7):
            self.post("memories", memory_type="STM", summary_text=f"纪要{i}"+"雨"*90).raise_for_status()
        mem = self.post("memories/compact").json()["created_ltm"]
        self.assertIn("纪要6", mem["summary_text"])
        self.turn()
        self.turn()
        r = self.post("rollback?message_limit=1", target_turn=1).json()
        self.assertEqual(len(r["messages"]), 1)
        self.assertEqual(len(self.get("messages")), 2)
        with db.db_session() as con:
            row = con.execute("SELECT source_json FROM memory_summaries WHERE id=?", (mem["id"],)).fetchone()
            self.assertEqual(len(json.loads(row[0])), 7)

    def test_output_and_oversize(self):
        self.assertEqual(reserve_output({"thinking_enabled": True, "thinking_budget": 4096},
                                       {"max_tokens": 2048}, 500), 6144)
        self.settings(context_window=4096, max_tokens=4096)
        p = self.get("prompt-preview?user_input=继续")
        self.assertTrue(p["budget_error"])
        self.assertEqual(self.post("turn/stream", content="继续").status_code, 400)
        self.assertEqual(self.stats(), (0, 0, 0, 0))

    def test_prologue_and_partial_turn(self):
        self.finish(self.stream("opening/stream", opening_pitch="开场"))
        self.assertEqual(self.get("prompt-preview")["history_turns_included"], 1)
        with db.db_session() as con:
            con.execute("INSERT INTO messages(save_id,turn_index,role,content) VALUES(?,2,'user','不完整')", (self.sid,))
        self.assertNotIn("不完整", str(self.get("prompt-preview")["messages"][1:]))
