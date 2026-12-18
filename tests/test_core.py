import io, unittest
from backend.core import read_response, validate_messages, ModelError

class Response(io.BytesIO):
    def __init__(self, body, mime="application/json"):
        super().__init__(body)
        self.headers={"Content-Type":mime}

class CoreTest(unittest.TestCase):
    def test_real_sse_mislabeled(self):
        r=Response(b'data: {"choices":[{"delta":{"content":"a"}}]}\n\ndata: {"choices":[{"delta":{"content":"b"},"finish_reason":"stop"}]}\n\ndata: [DONE]\n')
        self.assertEqual(list(read_response(r)),[{"type":"transport","mode":"sse"},{"type":"delta","text":"a"},{"type":"delta","text":"b"}])
    def test_complete_json(self):
        r=Response(b'{"choices":[{"message":{"content":"abc"}}]}',"text/event-stream")
        self.assertEqual(list(read_response(r)),[{"type":"transport","mode":"json"},{"type":"delta","text":"abc"}])
    def test_truncated(self):
        with self.assertRaises(ModelError): list(read_response(Response(b'data: {"choices":[{"delta":{"content":"a"}}]}\n')))
    def test_reasoning_not_exposed(self):
        r=Response(b'data: {"choices":[{"delta":{"reasoning_content":"secret"}}]}\ndata: [DONE]\n')
        self.assertEqual(list(read_response(r)),[{"type":"transport","mode":"sse"}])
    def test_length_limit_preserves_partial_reply(self):
        r=Response(b'data: {"choices":[{"delta":{"content":"partial"},"finish_reason":"length"}]}\n\n')
        events=read_response(r)
        self.assertEqual(next(events),{"type":"transport","mode":"sse"})
        self.assertEqual(next(events),{"type":"delta","text":"partial"})
        with self.assertRaisesRegex(ModelError,"输出长度上限"):next(events)
    def test_oversized_event(self):
        r=Response(b'data: {"choices":[]}\n\n'+b'data: '+b'x'*2097152+b'\n')
        with self.assertRaisesRegex(ModelError,"响应过长"):list(read_response(r))
    def test_user_role(self):
        with self.assertRaises(ValueError): validate_messages([{"role":"system","content":"x"}])
        self.assertEqual(validate_messages([{"role":"user","content":"hello"}]),[{"role":"user","content":"hello"}])

    def test_content_blocks_and_reasoning(self):
        raw=b'data: {"choices":[{"delta":{"content":[{"type":"text","text":"hello"},{"type":"reasoning","text":"secret"}]}}]}\n\ndata: [DONE]\n'
        self.assertEqual(list(read_response(Response(raw)))[1],{"type":"delta","text":"hello"})
    def test_bad_sse_and_bom_json(self):
        with self.assertRaises(ModelError):list(read_response(Response(b'data: broken\n\ndata: [DONE]\n')))
        raw=b'\xef\xbb\xbf{"choices":[{"message":{"content":"ok"}}]}'
        self.assertEqual(list(read_response(Response(raw)))[1]["text"],"ok")
    def test_preserve_input(self):
        self.assertEqual(validate_messages([{"role":"user","content":"  x\n    y\n"}])[0]["content"],"  x\n    y\n")

if __name__=="__main__": unittest.main()

class GatewayHeaders(unittest.TestCase):
    def test_opencode_gateway_headers_and_effort(self):
        import backend.core as core
        captured={}
        class Resp:
            headers={"Content-Type":"text/event-stream"}
            def __enter__(self):return self
            def __exit__(self,*a):return False
            def readline(self,n=-1):return b'data: {"choices":[{"delta":{"content":"ok"}}]}\n' if not captured.get("read") else b'data: [DONE]\n'
            def read(self,n=-1):return b''
        orig=core.urllib.request.build_opener
        class Opener:
            def open(self,req,timeout=None):
                captured["headers"]=dict(req.header_items())
                captured["payload"]=__import__("json").loads(req.data)
                captured["read"]=False
                r=Resp()
                def readline(n=-1):
                    if not captured["read"]:
                        captured["read"]=True
                        return b'data: {"choices":[{"delta":{"content":"ok"}}]}\n'
                    return b'data: [DONE]\n'
                r.readline=readline
                return r
        core.urllib.request.build_opener=lambda *a:Opener()
        try:
            row={"model":"muse-ember-1.1","url":"https://opencode.ai/inference/go/v1/chat/completions","key":"k","reasoning_effort":"medium"}
            out=list(core.stream(row,[{"role":"user","content":"hi"}]))
        finally:
            core.urllib.request.build_opener=orig
        self.assertEqual(captured["payload"]["reasoning_effort"],"medium")
        hdrs={k.lower():v for k,v in captured["headers"].items()}
        self.assertEqual(hdrs.get("x-opencode-session"),"may")
        self.assertIn("Mozilla",hdrs.get("user-agent",""))
