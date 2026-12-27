import tempfile, threading, time, unittest
from pathlib import Path
from unittest.mock import patch

from backend import memory, mio, mio_reader, planner, records, taskflows, user_context
from backend.storage import Store


class PersonalAgentCoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "test.sqlite")
        self.uid = self.store.create("alice", "password-123")["id"]

    def test_mio_reader_non_allowed_url_caches_and_charges(self):
        art = {"title": "Test News", "sourceUrl": "https://unlisted.example/item", "summary": "brief", "source": "feed"}
        key = mio.item_key(art)
        with self.store.db() as c:
            c.execute("CREATE TABLE IF NOT EXISTS mio_articles(uid TEXT NOT NULL,id TEXT NOT NULL,body TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(uid,id))")
        with patch.object(mio, "get_article", return_value=art), \
             patch.object(mio_reader, "may_supplement", return_value={"mode": "may_supplement", "body": "cached brief"}) as sup:
            first = mio_reader.read(self.store, self.uid, key, private=False, model_row={"model": "x"})
            second = mio_reader.read(self.store, self.uid, key, private=False, model_row={"model": "x"})
        self.assertEqual(first, second)
        self.assertEqual(sup.call_count, 1)

    def test_mio_reader_respects_charge_limit_and_releases_slots(self):
        art = {"title": "Quota News", "sourceUrl": "https://www.chinanews.com.cn/q", "summary": "fallback summary", "source": "feed"}
        key = mio.item_key(art)
        seen_slot_free = []

        orig_supplement = mio_reader.may_supplement

        def fake_supplement(a, m, charge=None):
            acquired = mio_reader.SLOTS.acquire(blocking=False)
            seen_slot_free.append(acquired)
            if acquired:
                mio_reader.SLOTS.release()
            return orig_supplement(a, m, charge=charge)

        with patch.object(mio, "get_article", return_value=art), \
             patch.object(mio_reader, "extract_page", return_value={"mode": "unavailable", "reason": "blocked"}), \
             patch.object(mio_reader, "model_stream") as ms, \
             patch.object(mio_reader, "may_supplement", side_effect=fake_supplement):
            # When charge returns False, model_stream must not be invoked.
            res = mio_reader.read(self.store, self.uid, key, private=True, model_row={"model": "x"}, charge=lambda: False)
        ms.assert_not_called()
        self.assertTrue(all(seen_slot_free), "SLOTS must be free before may_supplement runs")
        self.assertEqual(res["mode"], "may_supplement")

    def test_memory_provenance_candidates_and_relevance(self):
        memory.change(self.store, self.uid, {"action": "toggle", "enabled": True})
        for bad in ("external_web", "attachment", "mio_article"):
            with self.assertRaises(ValueError):
                memory.change(self.store, self.uid, {"action": "save", "body": "untrusted fact", "source": bad})
            with self.assertRaises(ValueError):
                memory.propose_candidate(self.store, self.uid, "untrusted fact", source=bad)

        cand = memory.propose_candidate(self.store, self.uid, "偏好简短中文汇报", source="diary_inferred", origin_ref="diary:1")
        self.assertIsNotNone(cand)
        self.assertEqual(len(memory.list_candidates(self.store, self.uid)), 1)
        memory.resolve_candidate(self.store, self.uid, cand["id"], "accept")
        self.assertEqual(len(memory.list_candidates(self.store, self.uid)), 0)
        meta = memory.view_with_meta(self.store, self.uid)
        self.assertEqual(meta["items"][0]["source"], "diary_inferred")

        # When entries exceed 50, context() ranks relevant items into the prompt window.
        for i in range(60):
            memory.change(self.store, self.uid, {"action": "save", "body": f"日常杂项条目 {i}"})
        memory.change(self.store, self.uid, {"action": "save", "body": "我最喜欢的编程语言是 Rust 异步框架"})
        # Push Rust entry out of the first 10 newest entries.
        for i in range(15):
            memory.change(self.store, self.uid, {"action": "save", "body": f"较新的普通事项 {i}"})
        selected = memory.context(self.store, self.uid, question="帮我查 Rust 异步生态")
        self.assertLessEqual(len(selected), 30)
        self.assertTrue(any("Rust" in x for x in selected))

    def test_user_context_extracts_focus_dicts_and_plans(self):
        memory.change(self.store, self.uid, {"action": "toggle", "enabled": True})
        memory.change(self.store, self.uid, {"action": "save", "body": "直接给结论"})
        mio.change_focus(self.store, self.uid, {"topic": "量子计算", "action": "follow"})
        records.save(self.store, self.uid, {"kind": "task", "title": "写周报", "body": "", "date": "2026-12-28", "done": False})
        ctx = user_context.snapshot(self.store, self.uid, "今天做什么")
        self.assertEqual(ctx["recentFocus"], ["量子计算"])
        self.assertEqual(ctx["activePlans"][0]["title"], "写周报")
        block = user_context.prompt_block(ctx)
        self.assertIn("量子计算", block)
        self.assertIn("写周报", block)
        starters = user_context.starters(self.store, self.uid)
        self.assertEqual(len(starters), 3)
        self.assertIn("量子计算", starters[0])
        self.assertIn("写周报", starters[1])

    def test_wants_background_and_taskflows_report_lifecycle(self):
        self.assertTrue(planner.wants_background("帮我放到后台研究一下 Agent 架构，做好汇报我"))
        self.assertTrue(planner.wants_background("查完告诉我"))
        self.assertFalse(planner.wants_background("你好，今天天气怎么样？"))

        done = threading.Event()
        run = taskflows.TaskRun(self.store, self.uid, "t1", "m1", "后台研究主题")

        def worker(bg_run):
            bg_run.result = "这是后台生成的最终汇报"
            bg_run.finish("completed")
            taskflows.save_report(self.store, self.uid, bg_run.id, "t1", "m1", bg_run.question, "completed", bg_run.result)
            done.set()

        tid = taskflows.spawn_background(self.store, self.uid, run, worker)
        self.assertTrue(done.wait(timeout=3))
        time.sleep(0.05)
        reports = taskflows.unseen_reports(self.store, self.uid)
        self.assertEqual(len(reports), 1)
        self.assertEqual(reports[0]["taskId"], tid)
        self.assertEqual(reports[0]["summary"], "这是后台生成的最终汇报")
        taskflows.mark_report_seen(self.store, self.uid, tid)
        self.assertEqual(taskflows.unseen_reports(self.store, self.uid), [])

    def test_memory_distill_respects_opt_in_provenance_secrets_and_interval(self):
        records.save(self.store, self.uid, {"kind": "diary", "title": "今日复盘", "body": "我每天早上七点跑步，偏好直接给结论的沟通方式。", "date": "2026-12-27", "origin": "手动"})
        records.save(self.store, self.uid, {"kind": "note", "title": "外部新闻", "body": "某外部文章说大家都爱用 X", "origin": "导入"})
        mcp_rec = records.save(self.store, self.uid, {"kind": "note", "title": "MCP 笔记", "body": "外部 Agent 猜测用户喜欢 Y", "origin": "手动"})
        with self.store.db() as c:
            c.execute("INSERT OR REPLACE INTO record_authors(uid,id,author) VALUES(?,?,?)", (self.uid, mcp_rec["id"], "Muse"))
        records.save(self.store, self.uid, {"kind": "note", "title": "密钥备忘", "body": "api_key=sk-1234567890abcdef", "origin": "手动"})
        # Disabled memory skips completely without charging.
        calls = []
        def fake_stream(row, msgs):
            calls.append(msgs)
            yield {"type": "delta", "text": '["每天早上七点跑步","api_key=secret"]'}
        self.assertEqual(memory.distill_candidates(self.store, self.uid, {"model": "m"}, lambda: True, stream_fn=fake_stream, now=100000), [])
        self.assertEqual(calls, [])

        memory.change(self.store, self.uid, {"action": "toggle", "enabled": True})
        staged = memory.distill_candidates(self.store, self.uid, {"model": "m"}, lambda: True, stream_fn=fake_stream, now=100000)
        self.assertEqual([x["body"] for x in staged], ["每天早上七点跑步"])
        self.assertEqual(staged[0]["source"], "diary_inferred")
        self.assertNotIn("外部文章", str(calls[0]))
        self.assertNotIn("外部 Agent 猜测", str(calls[0]))
        self.assertNotIn("sk-1234567890abcdef", str(calls[0]))

        # Within 24h interval, does not re-run.
        self.assertEqual(memory.distill_candidates(self.store, self.uid, {"model": "m"}, lambda: True, stream_fn=fake_stream, now=100500), [])
        self.assertEqual(len(calls), 1)

        # Even after 24h with no new records, does not burn quota.
        self.assertEqual(memory.distill_candidates(self.store, self.uid, {"model": "m"}, lambda: True, stream_fn=fake_stream, now=200000), [])
        self.assertEqual(len(calls), 1)

    def test_user_context_brief_is_zero_cost_and_unifies_modules(self):
        import json
        records.save(self.store, self.uid, {"kind": "task", "title": "先做这个", "body": "", "date": "2026-12-27", "done": False})
        records.save(self.store, self.uid, {"kind": "task", "title": "后做那个", "body": "", "date": "2026-12-30", "done": False})
        records.save(self.store, self.uid, {"kind": "task", "title": "已完成的", "body": "", "date": "2026-12-26", "done": True})
        d = records.save(self.store, self.uid, {"kind": "diary", "title": "Muse 晚间总结", "body": "内容", "date": "2026-12-27", "origin": "手动"})
        with self.store.db() as c:
            c.execute("INSERT OR REPLACE INTO record_authors(uid,id,author) VALUES(?,?,?)", (self.uid, d["id"], "Muse"))
            c.execute("CREATE TABLE IF NOT EXISTS mio_public_boards(id TEXT PRIMARY KEY,body TEXT NOT NULL,updated INTEGER NOT NULL)")
            c.execute("INSERT OR REPLACE INTO mio_public_boards VALUES(?,?,?)", ("b1", json.dumps({"title": "GitHub", "items": [{"id": "k1", "title": "New Agent Harness", "sourceUrl": "https://github.com/a/b"}]}, ensure_ascii=False), 1000))
        b = user_context.brief(self.store, self.uid)
        self.assertEqual([p["title"] for p in b["plans"]], ["先做这个", "后做那个"])
        self.assertEqual(b["latestDiary"]["author"], "Muse")
        self.assertEqual(b["signals"][0]["title"], "New Agent Harness")
        self.assertEqual(b["signals"][0]["source"], "GitHub")


if __name__ == "__main__":
    unittest.main()
