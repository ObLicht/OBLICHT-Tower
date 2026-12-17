import argparse
import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse
from .store import Store
from .brain import DemoBrain,Ollama
from .agents import Tower
from .api import make_server
from .doctor import inspect

def validate_catalog(entries):
    if not isinstance(entries,list) or len(entries)>100: raise ValueError("Catálogo: lista de até 100 produtos")
    ids=set()
    for e in entries:
        if not isinstance(e,dict) or set(e)!={"id","name","url","source","sample"}: raise ValueError("Campos inválidos")
        if any(not isinstance(e[k],str) or not 1<=len(e[k])<=500 for k in ["id","name","url","source"]) or type(e["sample"]) is not bool:
            raise ValueError("Tipos ou tamanho inválidos")
        if e["id"] in ids: raise ValueError("ID duplicado")
        ids.add(e["id"])
        u=urlparse(e["url"])
        if u.scheme!="https" or not u.hostname or u.username or u.password: raise ValueError("URL HTTPS inválida")
        if not e["sample"] and u.hostname not in {"shopee.com.br","www.shopee.com.br","s.shopee.com.br"}:
            raise ValueError("Somente links Shopee Brasil nesta versão")
    return entries

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--db",default="data/tower.sqlite3")
    p.add_argument("--brain",choices=["demo","ollama"],default="ollama")
    p.add_argument("--model",default=os.getenv("TOWER_MODEL","qwen2.5:1.5b"))
    sub=p.add_subparsers(dest="cmd",required=True)
    imp=sub.add_parser("import-catalog"); imp.add_argument("path")
    day=sub.add_parser("daily"); day.add_argument("--date")
    sub.add_parser("doctor"); sub.add_parser("run-once"); sub.add_parser("drain"); sub.add_parser("status")
    worker=sub.add_parser("worker"); worker.add_argument("--daily",action="store_true")
    serve=sub.add_parser("serve"); serve.add_argument("--port",type=int,default=8765)
    a=p.parse_args()
    store=Store(a.db)
    tower=Tower(store,DemoBrain() if a.brain=="demo" else Ollama(a.model))
    if a.cmd=="import-catalog":
        entries=validate_catalog(json.loads(Path(a.path).read_text(encoding="utf-8")))
        store.import_catalog(entries); print("Importados:",len(entries))
    elif a.cmd=="doctor": print(json.dumps(inspect(a.model,store),ensure_ascii=False,indent=2))
    elif a.cmd=="daily": print(tower.daily(a.date))
    elif a.cmd=="run-once": print("processed" if tower.run_once() else "empty")
    elif a.cmd=="drain":
        for _ in range(100):
            if not tower.run_once(): break
        print(json.dumps(store.snapshot(),ensure_ascii=False,indent=2))
    elif a.cmd=="status": print(json.dumps(store.snapshot(),ensure_ascii=False,indent=2))
    elif a.cmd=="worker":
        while True:
            if a.daily: tower.daily()
            if not tower.run_once(): time.sleep(5)
    elif a.cmd=="serve":
        make_server(tower,os.environ.get("TOWER_TOKEN",""),a.port).serve_forever()
if __name__=="__main__": main()
