import json
import unittest
from unittest.mock import Mock, patch
from backend import generation, system_tools
from backend.agent_runtime import AgentRuntime


def call(query):
    return {"type":"system.tool","name":"web.search","args":{"query":query}}


class AgentWebTests(unittest.TestCase):
    def runtime(self, question=None):
        return AgentRuntime(None,"account",None,{},lambda:True,{},web_question=question)

    @patch("backend.agent_runtime.search.search_web_queries")
    def test_auto_search_is_once_and_current_turn_only(self, search):
        search.return_value=[{"id":"1","title":"public"}]
        runtime=self.runtime("查一下 Python 3.14 发布日期")
        self.assertEqual(runtime.invoke(call("Python 3.14"))[0],search.return_value)
        with self.assertRaises(ValueError):
            runtime.invoke(call("发布日期"))
        search.assert_called_once_with(["Python 3.14"])

    @patch("backend.agent_runtime.search.search_web_queries")
    def test_rejects_disabled_private_or_invented_queries(self, search):
        for question, query in [
            (None,"Python"),
            ("查 Python","private memory"),
            ("不要联网，Python","Python"),
            ("查询 alice@example.com","alice@example.com"),
            ("手机号 13812345678","13812345678"),
        ]:
            with self.subTest(question=question):
                with self.assertRaises(ValueError):
                    self.runtime(question).invoke(call(query))
        search.assert_not_called()

    def test_direct_dispatch_cannot_bypass_turn_policy(self):
        with self.assertRaisesRegex(ValueError,"本轮授权"):
            system_tools.execute(None,"account",call("Python"),None,{},lambda:True,{})

    def test_search_results_are_streamed_and_returned_to_model(self):
        runtime=Mock()
        runtime.invoke.return_value=([{"id":"1","title":"Source","url":"https://example.com","snippet":"Fact"}],None,None)
        requests=[];events=[]
        def stream(row,messages):
            requests.append(messages)
            text="<may-ui>"+json.dumps(call("Python"))+"</may-ui>" if len(requests)==1 else "Answer [1]"
            yield {"type":"delta","text":text}
        generation.run({}, "system", [{"role":"user","content":"Python"}], runtime, {}, "Python",
                       charge=lambda:True,emit=events.append,stream_fn=stream)
        self.assertEqual(len(requests),2)
        self.assertIn("Fact",requests[1][-1]["content"])
        self.assertEqual([e for e in events if e["type"]=="sources"][0]["items"][0]["id"],"1")
        self.assertEqual(events[-1]["reason"],"completed")


if __name__=="__main__":
    unittest.main()
