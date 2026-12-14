import unittest
from unittest.mock import patch
from backend import memory
from backend.agent_runtime import AgentRuntime


class SimpleMemoryContextTests(unittest.TestCase):
    def test_all_saved_entries_are_available_in_order(self):
        items=[{"body":f"偏好 {i}"} for i in range(50)]
        with patch.object(memory,"view",return_value={"enabled":True,"items":items}):
            self.assertEqual(memory.context(None,"account","unrelated question"),
                             [item["body"] for item in items])

    def test_disabled_memory_is_not_injected(self):
        with patch.object(memory,"view",return_value={"enabled":False,"items":[{"body":"private"}]}):
            self.assertEqual(memory.context(None,"account"),[])

    def test_markdown_preserves_multiline_entries(self):
        self.assertEqual(memory.markdown(["第一行\n第二行","另一条"]),
                         "- 第一行\n  第二行\n- 另一条")

    def test_turn_opt_out_blocks_tool_before_execution(self):
        runtime=AgentRuntime(None,"account",None,None,lambda:True,{},allow_memory=False)
        with patch("backend.agent_runtime.system_tools.execute") as execute:
            with self.assertRaisesRegex(ValueError,"记忆已关闭"):
                runtime.invoke({"type":"system.tool","name":"memory.read","args":{}})
            execute.assert_not_called()


if __name__=="__main__":
    unittest.main()
