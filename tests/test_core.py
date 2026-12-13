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
    def test_user_role(self):
        with self.assertRaises(ValueError): validate_messages([{"role":"system","content":"x"}])
        self.assertEqual(validate_messages([{"role":"user","content":"hello"}]),[{"role":"user","content":"hello"}])

if __name__=="__main__": unittest.main()
