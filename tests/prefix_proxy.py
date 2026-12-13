"""CI-only proxy: model backend root mounted at /may-ai/, no shared root API."""
import http.client,threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
class PrefixProxy(BaseHTTPRequestHandler):
    def relay(self):
        if not self.path.startswith("/may-ai/"):
            self.send_error(404);return
        conn=http.client.HTTPConnection("127.0.0.1",4181,timeout=30)
        try:
            n=int(self.headers.get("Content-Length","0"))
            headers={k:v for k,v in self.headers.items() if k.lower() not in ("host","connection","accept-encoding")}
            conn.request(self.command,self.path[len("/may-ai"):],body=self.rfile.read(n) if n else None,headers=headers)
            r=conn.getresponse();self.send_response(r.status)
            for k,v in r.getheaders():
                if k.lower() not in ("connection","transfer-encoding","server","date"):self.send_header(k,v)
            self.end_headers()
            while True:
                data=r.read(8192)
                if not data:break
                self.wfile.write(data);self.wfile.flush()
        finally:conn.close()
    do_GET=relay
    do_POST=relay
    def log_message(self,*args):pass
if __name__=="__main__":ThreadingHTTPServer(("127.0.0.1",4182),PrefixProxy).serve_forever()
