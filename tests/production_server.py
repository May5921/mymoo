"""CI only: production static server with a deterministic local SSE upstream.
Never use real user data, credentials, or external model services.
"""
import json,os,tempfile,threading,time
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class Upstream(BaseHTTPRequestHandler):
    def do_GET(self):
        if not self.path.startswith("/api/feed"):
            self.send_error(404);return
        body=json.dumps({"total":1,"items":[{"id":"test-news","title":"测试开源资讯","summary":"真实测试夹具摘要","source_url":"https://example.org/article","meta_label":"CI fixture","published_at":"2026-12-14T00:00:00Z","category":"科技"}]},ensure_ascii=False).encode()
        self.send_response(200);self.send_header("Content-Type","application/json");self.send_header("Content-Length",str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0"))
        data=json.loads(self.rfile.read(n))
        assert data["model"]=="test-model"
        self.send_response(200)
        self.send_header("Content-Type","text/event-stream")
        self.end_headers()
        question=data["messages"][-1]["content"]
        # Model sees the server-owned completed approval receipts when it resumes.
        # A completed operation must yield a final answer, not another proposal.
        system=data["messages"][0]["content"]
        if isinstance(system,str) and "本轮在原任务内续接。" in system:
            receipt=json.loads(system[system.rindex("\n{"):].strip())
            receipts=receipt["previousApprovals"]
            assert receipts and all(x["status"] in ("completed","denied","failed","expired") for x in receipts)
            labels=[x.get("receipt",{}).get("label","") for x in receipts]
            chunks=["已更新信息偏好。" if any("MIO" in label for label in labels) else "已处理确认操作。"]
        elif isinstance(question,str) and "CI_NATIVE_WEB" in question:
            call={"type":"system.tool","name":"web.search","args":{"query":"Python 发布日期"}}
            chunks=["<may-ui>"+json.dumps(call,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and question.startswith("服务端工具真实结果") and "CI_SEARCH_SOURCE" in question:
            chunks=["已找到测试公开资料 [1]。"]
        elif isinstance(question,str) and "CI_MIO_CONTROL" in question:
            call={"type":"system.tool","name":"mio.preferences","args":{}}
            chunks=["<may-ui>"+json.dumps(call,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and question.startswith("服务端工具真实结果") and "mio.preferences" in question and "mio.preferences.set" not in question:
            result=json.loads(question.split("\n")[1])[0]["result"]
            call={"type":"system.tool","name":"mio.preferences.set","args":{"brief":"关注开源项目和设计","revision":result["revision"]}}
            chunks=["<may-ui>"+json.dumps(call,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and question.startswith("服务端工具真实结果") and "mio.preferences.set" in question:
            chunks=["已更新信息偏好。"]
        elif isinstance(question,str) and "六级作文模板" in question and "CI_CAPTURE" in question and "仅分析" not in question:
            call={"type":"memo.capture","title":"六级作文模板","source":"current_message"}
            chunks=["<may-ui>"+json.dumps(call,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and "CI_COMPOSE" in question:
            call={"type":"memo.capture","title":"设计结论","source":"composed","body":"导航保持开放，选中状态按需突出。"}
            chunks=["<may-ui>"+json.dumps(call,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and "Memo联动验收" in question and "帮我记下" in question:
            proposal={"type":"record","title":"新建笔记","action":"create","record":{"kind":"note","title":"Memo联动验收笔记","body":"通过对话创建的测试记录"}}
            chunks=["我整理好了，确认后保存。<may-ui>"+json.dumps(proposal,ensure_ascii=False)+"</may-ui>"]
        elif isinstance(question,str) and "排版验收" in question:
            fixture="# 聊天排版验收\n\n普通段落需要清晰易读，重点信息使用 **加粗**，而不是每句话都单独加标题。\n\n## 内容结构\n\n- 列表第一项：信息分组。\n- 列表第二项：保留适当行距。\n\n| 项目 | 数值 |\n| --- | ---: |\n| 响应 | 120 ms |\n| 精度 | 98.5% |\n\n行内公式 \\(E=mc^2\\)，独立公式：\n\n\\[\\frac{1}{n}\\sum_{i=1}^{n}x_i\\]\n\n## 代码示例\n\n"+chr(96)*3+"python\nfor i in range(3):\n    print(i)\n"+chr(96)*3+"\n\n排版验收结束。"
            chunks=[fixture[i:i+19] for i in range(0,len(fixture),19)]
        else:chunks=("生产包","测试通过")
        for text in chunks:
            self.wfile.write(("data: "+json.dumps({"choices":[{"delta":{"content":text}}]},ensure_ascii=False)+"\n\n").encode())
            self.wfile.flush()
        self.wfile.write(b"data: [DONE]\n\n")
    def log_message(self,*args):pass
if __name__=="__main__":
    upstream=ThreadingHTTPServer(("127.0.0.1",0),Upstream)
    threading.Thread(target=upstream.serve_forever,daemon=True).start()
    with tempfile.TemporaryDirectory(prefix="may-ci-") as tmp:
        os.environ.update(MAY_DB=tmp+"/smoke.sqlite3",MAY_SINGLE_USER="1",MAY_PORT="4181",MAY_HOST="127.0.0.1",MAY_MODELS=json.dumps([{"id":"smoke","name":"Smoke","model":"test-model","url":f"http://127.0.0.1:{upstream.server_port}/chat/completions","allow_no_key":True}]),MAY_DEFAULT_MODEL="smoke",MAY_SANDBOX_ENABLED="0",MAY_MIO_WORKER="0",MAY_MIO_PUBLIC_SOURCES="0",MAY_MIO_MARKET="0",MAY_MIO_TAVILY="0",MAY_MIO_URL=f"http://127.0.0.1:{upstream.server_port}")
        from backend import mio_public
        def fixture_board(spec):
            key,title,_=spec
            x=mio_public.item("测试公共热点","https://example.org/public",title,"公共榜单测试摘要")
            return {"id":key,"title":title,"items":[{**x,"rank":1}],"updated":1,"status":"live"}
        mio_public.read_board=fixture_board
        from backend import server,search,mio_delivery,mio_market
        from backend.storage import Store
        # Seed two deterministic signals in the market as well as initial delivery.
        # Preference edits in preceding smoke tests legitimately replace the delivery.
        fixture=Store(os.environ["MAY_DB"]);owner=fixture.bootstrap_personal(server.PASSWORD)["id"]
        fixture_articles=[{"id":f"now-{i}","title":f"此刻真实资讯 {i}","summary":f"摘要 {i}","source":"CI fixture","sourceUrl":f"https://example.org/now-{i}","readerMode":"authorized_feed","readerBody":f"独立站内正文 {i}","publishedAt":"2026-12-27","category":"测试","cover":""} for i in (1,2)]
        with fixture.db() as c:
            mio_delivery.tables(c)
            mio_market.tables(c)
            for article in fixture_articles:
                c.execute("INSERT INTO mio_market VALUES(?,?,?,?,?,?)",(article["id"],json.dumps(article,ensure_ascii=False),article["source"],1000,1,1))
            c.execute("INSERT INTO mio_delivery VALUES(?,?,?,?,?,?)",(owner,-1,1,json.dumps({"items":fixture_articles},ensure_ascii=False),2**52,1))
        def fixture_search(queries, freshness=""):
            assert queries==["Python 发布日期"],queries
            time.sleep(.8)
            return [{"id":"1","title":"CI_SEARCH_SOURCE","url":"https://example.org/python","snippet":"确定性公开证据","date":"2026-12-14","provider":"CI fixture"}]
        server.search_ready=lambda:True
        search.search_web_queries=fixture_search
        server.main()
