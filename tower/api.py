import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def make_server(tower, token, port=8765):
    if len(token)<32: raise ValueError("Token local deve ter pelo menos 32 caracteres")
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args): pass
        def reply(self,code,body):
            data=json.dumps(body,ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.send_header("Content-Length",str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        def authorize(self):
            incoming=self.headers.get("Authorization","")
            if not hmac.compare_digest(incoming.encode(),("Bearer "+token).encode()):
                self.reply(401,{"error":"unauthorized"})
                return False
            return True
        def do_GET(self):
            if not self.authorize(): return
            if self.path=="/v1/state": self.reply(200,tower.store.snapshot())
            else: self.reply(404,{"error":"not_found"})
        def do_POST(self):
            if not self.authorize(): return
            if self.path!="/v1/daily": self.reply(404,{"error":"not_found"}); return
            # Schedule only; never run or publish via HTTP.
            try:
                size=int(self.headers.get("Content-Length","0"))
                if not 0<=size<=1024: raise ValueError()
                if size and json.loads(self.rfile.read(size))!={}: raise ValueError()
                ident=tower.daily()
                self.reply(202,{"task":ident,"status":"accepted_or_existing"})
            except (ValueError,TypeError): self.reply(400,{"error":"invalid_body"})
    return ThreadingHTTPServer(("127.0.0.1",port),Handler)
