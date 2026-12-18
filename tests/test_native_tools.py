import io,json,unittest
from unittest.mock import Mock
from backend import core,generation

class Response(io.BytesIO):
    headers={"Content-Type":"text/event-stream"}

class NativeToolsTests(unittest.TestCase):
    def test_fragmented_native_calls_and_private_reasoning(self):
        def packet(delta,reason=None):
            return ("data: "+json.dumps({"choices":[{"delta":delta,"finish_reason":reason}]})+"\n\n").encode()
        body=packet({"reasoning_content":"private","tool_calls":[{"index":0,"id":"call_1","function":{"name":"may_tool","arguments":"{\"name\":"}}]})
        body+=packet({"tool_calls":[{"index":0,"function":{"arguments":"\"memory.read\",\"args\":{}}"}}]},"tool_calls")+b"data: [DONE]\n\n"
        result=list(core.read_response(Response(body),native=True))
        self.assertEqual(result[-1]["type"],"native_calls")
        self.assertEqual(result[-1]["reasoning"],"private")
        self.assertEqual(json.loads(result[-1]["calls"][0]["function"]["arguments"])["name"],"memory.read")
        self.assertFalse(any(e["type"]=="delta" for e in result))

    def test_native_loop_returns_tool_call_id_without_exposing_reasoning(self):
        events=[];requests=[]
        runtime=Mock()
        runtime.invoke.return_value=({"fact":"found"},None,None)
        def stream(row,messages,**kwargs):
            requests.append((messages,kwargs))
            if len(requests)==1:
                yield {"type":"native_calls","calls":[{"id":"call_1","type":"function","function":{"name":"may_tool","arguments":json.dumps({"name":"memory.read","args":{}})}}],"reasoning":"private"}
            else:
                yield {"type":"delta","text":"answer"}
        generation.run({"native_tools":True},"system",[{"role":"user","content":"question"}],runtime,{},"question",charge=lambda:True,emit=events.append,stream_fn=stream)
        self.assertEqual(requests[1][0][-1]["tool_call_id"],"call_1")
        self.assertEqual(requests[1][0][-2]["reasoning_content"],"private")
        self.assertNotIn("private",json.dumps(events))
        self.assertEqual(events[-1]["reason"],"completed")

if __name__=="__main__":unittest.main()
