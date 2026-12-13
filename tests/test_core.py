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
