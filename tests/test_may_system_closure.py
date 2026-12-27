import json, tempfile, unittest
from pathlib import Path

from backend import artifacts, confirmations, memory, mio, mio_library, records, system_tools, taskflows, watch
from backend.storage import Store


class MaySystemClosureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "test.sqlite")
        self.uid = self.store.create("alice", "password-123")["id"]
        self.other = self.store.create("bob", "password-456")["id"]

    def _confirm(self, call):
        view = confirmations.propose(self.store, self.uid, "system", call)
        return confirmations.resolve(self.store, self.uid, view["token"], "confirm", None, lambda: True)

    def test_memo_read_filters_by_mcp_author_and_memo_complete_works(self):
        human = records.save(self.store, self.uid, {"kind": "diary", "title": "手写日记", "body": "自己写的", "date": "2026-12-27", "origin": "手动"})
        agent = records.save(self.store, self.uid, {"kind": "diary", "title": "Muse 日记", "body": "外部写入", "date": "2026-12-27", "origin": "手动"})
        with self.store.db() as c:
            c.execute("INSERT OR REPLACE INTO record_authors(uid,id,author) VALUES(?,?,?)", (self.uid, agent["id"], "Muse"))
        data, _ = system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "memo.read", "args": {"query": "日记", "author": "Muse"}}, "UTC", None, lambda: True, {})
        self.assertEqual([x["id"] for x in data["items"]], [agent["id"]])
        self.assertEqual(data["items"][0]["author"], "Muse")
        self.assertNotIn(human["id"], [x["id"] for x in data["items"]])

        # Complete & reopen regular task through confirmation boundary
        task = records.save(self.store, self.uid, {"kind": "task", "title": "整理资料", "body": "", "date": "2026-12-27", "done": False})
        receipt = self._confirm({"type": "system.tool", "name": "memo.complete", "args": {"id": task["id"], "revision": task["revision"], "done": True}})
        self.assertEqual(receipt["target"], "record")
        self.assertTrue(records.get(self.store, self.uid, task["id"])["done"])

    def test_mio_library_read_and_write_via_confirmation(self):
        art = {"title": "Deep Agent Paper", "sourceUrl": "https://example.com/a", "summary": "s", "source": "example"}
        key = mio.item_key(art)
        with self.store.db() as c:
            c.execute("INSERT OR REPLACE INTO mio_articles VALUES(?,?,?,?)", (self.uid, key, json.dumps(art, ensure_ascii=False), 1000))
        receipt = self._confirm({"type": "system.tool", "name": "mio.library.set", "args": {"action": "save", "target": key}})
        self.assertEqual(receipt["target"], "mio")
        shelf, _ = system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "mio.library", "args": {}}, "UTC", None, lambda: True, {})
        self.assertEqual([x["key"] for x in shelf["later"]], [key])
        self._confirm({"type": "system.tool", "name": "mio.library.set", "args": {"action": "remove", "target": key}})
        shelf2, _ = system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "mio.library", "args": {}}, "UTC", None, lambda: True, {})
        self.assertEqual(shelf2["later"], [])

    def test_watch_manage_and_tasks_list_cancel(self):
        rem_id = watch.create_reminder(self.store, self.uid, {"title": "开会", "due": "2027-01-01T10:00:00+00:00"})
        rec = self._confirm({"type": "system.tool", "name": "watch.manage", "args": {"action": "pause", "id": rem_id}})
        self.assertEqual(rec["target"], "watch")
        self.assertEqual(watch.listing(self.store, self.uid)["tasks"][0]["status"], "paused")

        run = taskflows.TaskRun(self.store, self.uid, "t1", "m1", "测试任务")
        tid = run.start()
        listed, _ = system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "tasks.list", "args": {}}, "UTC", None, lambda: True, {})
        self.assertEqual([x["id"] for x in listed["items"]], [tid])
        t_rec = self._confirm({"type": "system.tool", "name": "tasks.cancel", "args": {"id": tid}})
        self.assertEqual(t_rec["target"], "task")
        self.assertEqual(taskflows.listing(self.store, self.uid)[0]["status"], "cancelled")

    def test_memory_manage_candidates_and_work_save(self):
        memory.change(self.store, self.uid, {"action": "toggle", "enabled": True})
        cand = memory.propose_candidate(self.store, self.uid, "回复尽量先给结论", source="diary_inferred")
        cands, _ = system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "memory.candidates", "args": {}}, "UTC", None, lambda: True, {})
        self.assertEqual([x["id"] for x in cands["items"]], [cand["id"]])
        m_rec = self._confirm({"type": "system.tool", "name": "memory.manage", "args": {"action": "accept_candidate", "value": cand["id"]}})
        self.assertEqual(m_rec["target"], "memory")
        self.assertEqual([x["body"] for x in memory.view(self.store, self.uid)["items"]], ["回复尽量先给结论"])

        w_rec = self._confirm({"type": "system.tool", "name": "work.save", "args": {"title": "周报草稿", "body": "# 本周进展\n- 完成集成", "language": "markdown"}})
        self.assertEqual(w_rec["target"], "work")
        self.assertEqual(len(artifacts.listing(self.store, self.uid)), 1)
        self.assertEqual(artifacts.listing(self.store, self.other), [])

    def test_write_tools_blocked_without_approval_and_thread_validation_accepts_new_targets(self):
        with self.assertRaisesRegex(ValueError, "不允许修改"):
            system_tools.execute(self.store, self.uid, {"type": "system.tool", "name": "work.save", "args": {"title": "x", "body": "y", "language": "markdown"}}, "UTC", None, lambda: True, {})
        # Confirm validate_thread accepts work/memory/task receipt targets
        from backend.storage import validate_thread
        validate_thread({
            "id": "t1", "title": "test", "updated": 1,
            "messages": [
                {"id": "u1", "role": "user", "content": "hi"},
                {"id": "a1", "role": "assistant", "content": "ok", "systemActions": [
                    {"target": "work", "id": "a" * 32, "label": "已保存作品"},
                    {"target": "memory", "label": "已记住"},
                    {"target": "task", "label": "已停止任务"},
                ]},
            ],
        })


if __name__ == "__main__":
    unittest.main()
