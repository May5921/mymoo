import json,http.client,tempfile,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
import unittest
from unittest.mock import Mock, patch
from backend import generation, system_tools, server, search as search_adapter, research, planner
from backend.storage import Store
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

    def test_public_query_rewrite_is_current_turn_and_private_context_fail_closed(self):
        self.assertTrue(planner.public_query("查一下 Python 3.14 的最新发布日期","Python 3.14 发布日期"))
        self.assertFalse(planner.public_query("查一下 Python 3.14","Python private"))
        self.assertFalse(planner.public_query("我的手机号码是13812345678，查 Python","Python"))
        self.assertFalse(planner.public_turn("你好"))
        self.assertFalse(planner.public_turn("查一下我之前保存的笔记"))
        with patch("backend.agent_runtime.search.search_web_queries") as source:
            runtime=self.runtime("查 Python 最新版本")
            runtime.private_read_used=True
            with self.assertRaises(ValueError):runtime.invoke(call("Python"))
            source.assert_not_called()

    def test_read_uses_only_current_public_urls_and_preserves_source_ids(self):
        runtime=AgentRuntime(None,"account",None,{},lambda:True,{},web_question="查 Python 发布日期，再读 https://example.org/report",web_read_available=True)
        row={"id":"1","title":"Source","url":"https://example.org/report","snippet":"Preview","provider":"test","date":""}
        with patch("backend.agent_runtime.search.search_web_queries",return_value=[row]) as source,patch("backend.agent_runtime.research.extract",return_value=[{**row,"text":"Actual article text","provider":"extract"}]) as extract:
            runtime.invoke({"type":"system.tool","name":"web.search","args":{"queries":["Python","发布日期"]}})
            source.assert_called_once_with(["Python","发布日期"])
            with self.assertRaises(ValueError):runtime.invoke({"type":"system.tool","name":"web.read","args":{"urls":["https://example.org/unseen"]}})
            result=runtime.invoke({"type":"system.tool","name":"web.read","args":{"urls":[row["url"]]}})[0]
            self.assertEqual(result[0]["id"],"1");self.assertEqual(result[0]["text"],"Actual article text")
            extract.assert_called_once_with([row["url"]])
            with self.assertRaises(ValueError):runtime.invoke({"type":"system.tool","name":"web.read","args":{"urls":[row["url"]]}})

    def test_default_http_path_is_model_directed_and_no_provider_on_plain_or_private(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");uid=store.create("tester","long-password")["id"];cookie="may_session="+store.issue({"id":uid})
            httpd=ThreadingHTTPServer(("127.0.0.1",0),server.Handler);worker=threading.Thread(target=httpd.serve_forever,daemon=True);worker.start()
            try:
                def request(question,**kwargs):
                    conn=http.client.HTTPConnection("127.0.0.1",httpd.server_port,timeout=10)
                    try:
                        payload={"messages":[{"role":"user","content":question}],**kwargs}
                        conn.request("POST","/api/chat",json.dumps(payload),{"Cookie":cookie,"Content-Type":"application/json","X-May-Request":"1"})
                        r=conn.getresponse();self.assertEqual(r.status,200);return [json.loads(line) for line in r.read().splitlines()]
                    finally:conn.close()
                requests=[]
                def model(row,messages):
                    requests.append(messages)
                    q=messages[-1]["content"]
                    if "服务端工具真实结果" in q:yield {"type":"delta","text":"结果 [1]" if "Public fact" in q else "无法核实"}
                    elif "Python" in q:yield {"type":"delta","text":"<may-ui>"+json.dumps(call("Python"))+"</may-ui>"}
                    else:yield {"type":"delta","text":"你好"}
                row={"id":"mock","model":"mock","url":"https://example.org","key":"test"}
                source={"id":"1","title":"Source","snippet":"Public fact","url":"https://example.org/report","provider":"test","date":""}
                with patch.object(server,"STORE",store),patch.object(server,"SINGLE_USER",False),patch.object(server,"SECURE_COOKIE",False),patch.object(server,"DEFAULT_MODEL",row),patch.object(server,"stream",model),patch.object(server,"search_ready",return_value=True),patch("backend.agent_runtime.search.search_web_queries",return_value=[source]) as external:
                    e=request("你好");self.assertEqual(len(requests),1);external.assert_not_called();self.assertFalse(any(x["type"]=="sources" for x in e))
                    before=len(requests);e=request("请查 Python 最新版本");self.assertEqual(len(requests)-before,2);external.assert_called_once_with(["Python"])
                    self.assertTrue(any(x["type"]=="sources" for x in e));self.assertTrue(any(x.get("text")=="找到 1 条来源，正在整理回答" for x in e))
                    for q,kw in [("不要联网，Python",{}),("查 Python，我的手机是13812345678",{}),("查 Python",{"search":"off"})]:
                        e=request(q,**kw);self.assertFalse(any(x["type"]=="sources" for x in e));self.assertTrue(any(x["type"]=="warning" for x in e))
                    self.assertEqual(external.call_count,1)
                    external.return_value=[];e=request("查 Python 最新价格");self.assertTrue(any(x["type"]=="warning" and "没有取得" in x["text"] for x in e));self.assertFalse(any(x["type"]=="sources" for x in e))
            finally:httpd.shutdown();httpd.server_close();worker.join()

    def test_native_function_and_text_protocol_share_the_same_web_execution(self):
        row={"native_tools":True};requests=[];events=[];runtime=self.runtime("查 Python")
        def model(row,messages,**kwargs):
            requests.append(messages)
            if len(requests)==1:yield {"type":"native_calls","calls":[{"id":"call_1","type":"function","function":{"name":"may_tool","arguments":json.dumps({"name":"web.search","args":{"query":"Python"}})}}]}
            else:yield {"type":"delta","text":"来源 [1]"}
        with patch("backend.agent_runtime.search.search_web_queries",return_value=[{"id":"1","title":"Source","url":"https://example.org","snippet":"public"}]) as external:
            generation.run(row,"system",[{"role":"user","content":"查 Python"}],runtime,{},"查 Python",charge=lambda:True,emit=events.append,stream_fn=model)
        external.assert_called_once_with(["Python"]);self.assertEqual(requests[1][-1]["role"],"tool");self.assertEqual(requests[1][-1]["tool_call_id"],"call_1")
        self.assertTrue(any(x["type"]=="sources" for x in events))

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
