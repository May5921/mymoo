"""Verify the running local May deployment without printing private records."""
import argparse,json,urllib.request
from html.parser import HTMLParser
from urllib.parse import urlsplit,urljoin

class Assets(HTMLParser):
    def __init__(self):
        super().__init__();self.paths=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and attrs.get("src"):self.paths.append(attrs["src"])
        if tag=="link" and attrs.get("rel") in ("stylesheet","modulepreload"):self.paths.append(attrs.get("href",""))

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--port",type=int,default=8765)
    args=parser.parse_args()
    base=f"http://127.0.0.1:{args.port}"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def fetch(path,limit=16*1024*1024):
        with opener.open(base+path,timeout=10) as r:
            body=r.read(limit+1)
            if len(body)>limit:raise RuntimeError("response exceeds limit")
            return r.headers.get_content_type(),body
    try:
        mime,body=fetch("/")
        if mime!="text/html":raise RuntimeError("首页 MIME 异常")
        html=Assets();html.feed(body.decode("utf-8"))
        if not any(p.endswith(".js") for p in html.paths):raise RuntimeError("未发现已构建的 JavaScript 入口")
        for path in html.paths:
            p=urlsplit(urljoin("/",path))
            if p.scheme or p.netloc or not p.path.startswith("/assets/"):raise RuntimeError("非预期的静态资源路径")
            mime,body=fetch(p.path)
            if (p.path.endswith(".js") and mime not in ("text/javascript","application/javascript")) or (p.path.endswith(".css") and mime!="text/css"):raise RuntimeError("静态资源 MIME 异常: "+p.path)
            if not body:raise RuntimeError("静态资源为空")
        print("PASS: production index and referenced assets")
        mime,body=fetch("/api/auth")
        auth=json.loads(body)
        if mime!="application/json" or not isinstance(auth.get("singleUser"),bool):raise RuntimeError("认证接口异常")
        if not auth["singleUser"]:
            # Account mode: unauthenticated checks must not read private data.
            print("PASS: account mode (login required for history and configuration)")
            return 0
        if not isinstance(auth.get("user"),dict):raise RuntimeError("个人模式未初始化")
        mime,body=fetch("/api/threads")
        history=json.loads(body)
        if mime!="application/json" or type(history.get("revision")) is not int or not isinstance(history.get("threads"),list):raise RuntimeError("历史接口异常")
        mime,body=fetch("/api/config")
        config=json.loads(body)
        if mime!="application/json" or not all(type(config.get(k)) is bool for k in ("available","vision","search")):raise RuntimeError("配置接口异常")
        print("PASS: personal mode, history and configuration endpoints")
        if not config["available"]:raise RuntimeError("内置模型尚未配置")
        print("PASS: model configured (real upstream not tested)")
    except Exception as exc:
        print("FAIL:",type(exc).__name__,str(exc)[:200])
        return 1
    return 0
if __name__=="__main__":raise SystemExit(main())
