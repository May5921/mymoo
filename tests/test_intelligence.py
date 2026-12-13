import tempfile, unittest
from pathlib import Path
from backend.storage import Store
from backend import memory,context,planner

class IntelligenceTest(unittest.TestCase):
    def test_context(self):
        messages=[{"role":"user","content":"My favorite editor is Emacs"},{"role":"assistant","content":"Noted"}]
        for i in range(35):messages.append({"role":"user" if i%2==0 else "assistant","content":"unrelated "+str(i)})
        messages.append({"role":"user","content":"What is my favorite editor?"})
        recent,archive,omitted=context.select(messages)
        self.assertEqual(recent[-1],messages[-1])
        self.assertGreater(omitted,0)
        self.assertTrue(any("Emacs" in x["excerpt"] for x in archive))
    def test_plan(self):
        self.assertTrue(planner.forbidden("不要联网，直接回答"))
        self.assertTrue(planner.forbidden("Don't search the web"))
        self.assertEqual(planner.parse('{"search":true,"queries":["a","b","c"]}'),["a","b"])
        self.assertEqual(planner.parse('{"search":false,"queries":["a"]}'),[])
        self.assertEqual(planner.parse("bad json"),[])
    def test_memory_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"test.db")
            a=store.create("alice","longpassword")["id"]
            b=store.create("bob","otherpassword")["id"]
            state=memory.change(store,a,{"action":"save","body":"喜欢简洁回答"})
            mid=state["items"][0]["id"]
            self.assertEqual(memory.context(store,a,"回答"),[])
            memory.change(store,a,{"action":"toggle","enabled":True})
            self.assertEqual(memory.context(store,a,"回答"),["喜欢简洁回答"])
            self.assertEqual(memory.view(store,b)["items"],[])
            with self.assertRaises(ValueError):memory.change(store,b,{"action":"delete","id":mid})
            memory.change(store,a,{"action":"save","id":mid,"body":"喜欢详细回答"})
            self.assertEqual(memory.context(store,a,"回答"),["喜欢详细回答"])
            memory.change(store,a,{"action":"clear"})
            self.assertEqual(memory.context(store,a,"回答"),[])
