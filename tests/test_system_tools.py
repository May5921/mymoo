import tempfile,unittest,json
from pathlib import Path
from unittest.mock import patch
from backend.storage import Store
from backend import system_tools as st,ui,mio,records

class SystemToolTests(unittest.TestCase):
    def test_model_tools_read_write_and_scope(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/"db");u=s.bootstrap_personal()["id"];v=s.create("other","longpassword")["id"];known={};observed={}
            def call(n,a,uid=u,allow=True):
                return st.execute(s,uid,{"type":"system.tool","name":n,"args":a},"UTC",None,lambda:False,known,allow_write=allow,observed=observed)
            pref={"brief":"开源项目与六级","revision":0}
            with self.assertRaises(ValueError):call("mio.preferences.set",pref)
            call("mio.preferences",{})
            with self.assertRaises(ValueError):call("mio.preferences.set",pref,allow=False)
            state,event=call("mio.preferences.set",pref)
            self.assertEqual(state["brief"],pref["brief"]);self.assertEqual(event["target"],"mio")
            with self.assertRaises(ValueError):call("mio.preferences.set",pref)
            self.assertEqual(mio.preferences(s,v)["brief"],"")
            item={"id":"x","title":"真实开源项目","summary":"内容","sourceUrl":"https://example.org/x","source":"来源","publishedAt":"2026-12-14","category":"科技","cover":""}
            with patch.dict("os.environ",{"MAY_MIO_MARKET":"0","MAY_MIO_PUBLIC_SOURCES":"0"}), patch("backend.mio.feed",return_value={"items":[item],"total":1}):
                result,_=call("mio.read",{"stream":"discover"})
                key=result["items"][0]["key"]
            saved,event=call("mio.save",{"key":key})
            self.assertEqual(event["target"],"record")
            self.assertIn(item["sourceUrl"],records.get(s,u,saved["id"])["body"])
            self.assertFalse(call("mio.save",{"key":key})[0]["created"])
            with self.assertRaises(ValueError):call("mio.save",{"key":key},uid=v)
            call("mio.feedback",{"key":key,"vote":"hide"})
            self.assertEqual(mio.preferences(s,u)["votes"][key],"hide")
            note,_=call("memo.get",{"id":saved["id"]});self.assertIn(saved["id"],known)
            with self.assertRaises(ValueError):call("memo.get",{"id":saved["id"]},uid=v)
            with self.assertRaises(ValueError):st.validate({"type":"system.tool","name":"shell","args":{}})
            p=ui.Parser();raw={"type":"system.tool","name":"mio.preferences","args":{}}
            self.assertEqual(p.feed("<may-ui>"+json.dumps(raw)+"</may-ui>"),[{"type":"system_tool","item":raw}])

    def test_recent_focus_runtime_is_reversible_and_separately_gated(self):
        from backend.agent_runtime import AgentRuntime
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/"db");u=store.bootstrap_personal()["id"]
            call={"type":"system.tool","name":"mio.focus","args":{"topic":"英语六级","action":"follow"}}
            blocked=AgentRuntime(store,u,"UTC",None,lambda:False,{})
            with self.assertRaises(ValueError):blocked.invoke(call)
            runtime=AgentRuntime(store,u,"UTC",None,lambda:False,{},allow_focus=True)
            data,proposal,receipt=runtime.invoke(call)
            self.assertIsNone(proposal)
            self.assertEqual(data["focus"][0]["topic"],"英语六级")
            self.assertEqual(receipt["stream"],"discover")
            data,proposal,receipt=runtime.invoke({**call,"args":{"topic":"英语六级","action":"remove"}})
            self.assertEqual(data["focus"],[])
