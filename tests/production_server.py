"""CI only: production static server with a deterministic local SSE upstream.
Never use real user data, credentials, or external model services.
"""
import json,os,tempfile,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Upstream(BaseHTTPRequestHandler):
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0"))
        data=json.loads(self.rfile.read(n))
        assert data["model"]=="test-model"
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.end_headers()
        for text in ("生产包","测试通过"):
            self.wfile.write(("data: "+json.dumps({"choices":[{"delta":{"content":text}}]},ensure_ascii=False)+"\n\n").encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")
    def log_message(self,*args):pass
if __name__=="__main__":
    upstream=ThreadingHTTPServer(("127.0.0.1",0),Upstream)
    threading.Thread(target=upstream.serve_forever,daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="may-ci-") as tmp:
        os.environ.update(MAY_DB=tmp+"/smoke.sqlite3",MAY_SINGLE_USER="1",MAY_PORT="4181",MAY_HOST="127.0.0.1",MAY_MODELS=json.dumps([{"id":"smoke","name":"Smoke","model":"test-model","url":f"http://127.0.0.1:{upstream.server_port}/chat/completions","allow_no_key":True}]),MAY_DEFAULT_MODEL="smoke",MAY_SANDBOX_ENABLED="0")
        from backend.server import main
        main()
