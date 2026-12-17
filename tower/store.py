import json
import sqlite3
import time
import uuid
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, agent TEXT NOT NULL,
 payload TEXT NOT NULL, idem TEXT UNIQUE NOT NULL,
 status TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
 available REAL NOT NULL, updated REAL NOT NULL,
 lease TEXT, result TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS events (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL NOT NULL,
 task TEXT, agent TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memory (
 agent TEXT NOT NULL, key TEXT NOT NULL, value TEXT NOT NULL,
 updated REAL NOT NULL, PRIMARY KEY(agent,key)
);
CREATE TABLE IF NOT EXISTS products (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL,
 source TEXT NOT NULL, sample INTEGER NOT NULL
);
"""
def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript(SCHEMA)

    def connect(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA busy_timeout=10000")
        c.execute("PRAGMA journal_mode=WAL")
        return c

    @staticmethod
    def event(c, task, agent, event, detail):
        c.execute("INSERT INTO events(at,task,agent,event,detail) VALUES(?,?,?,?,?)",
                  (time.time(), task, agent, event, dump(detail)))

    def enqueue(self, kind, agent, payload, idem):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            old = c.execute("SELECT * FROM tasks WHERE idem=?", (idem,)).fetchone()
            if old:
                if (old["kind"], old["agent"], old["payload"]) != (kind, agent, dump(payload)):
                    raise ValueError("Chave de idempotência em conflito")
                return old["id"]
            ident = uuid.uuid4().hex
            now = time.time()
            c.execute("INSERT INTO tasks(id,kind,agent,payload,idem,status,available,updated) VALUES(?,?,?,?,?,'queued',?,?)",
                      (ident,kind,agent,dump(payload),idem,now,now))
            self.event(c,ident,agent,"queued",{"kind":kind})
            return ident

    def claim(self, max_attempts=2, lease_seconds=600):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            now = time.time()
            stale = c.execute("SELECT * FROM tasks WHERE status='running' AND updated<?", (now-lease_seconds,)).fetchall()
            for row in stale:
                status = "failed" if row["attempts"] >= max_attempts else "queued"
                c.execute("UPDATE tasks SET status=?,lease=NULL,updated=?,available=?,error=? WHERE id=?",
                          (status,now,now,"Lease expirado",row["id"]))
                self.event(c,row["id"],"nexus","lease_expired",{"status":status,"owner":row["agent"]})
            row = c.execute("SELECT * FROM tasks WHERE status='queued' AND available<=? ORDER BY available,id LIMIT 1",(now,)).fetchone()
            if not row:
                return None
            lease = uuid.uuid4().hex
            c.execute("UPDATE tasks SET status='running',attempts=attempts+1,lease=?,updated=? WHERE id=?",
                      (lease,now,row["id"]))
            self.event(c,row["id"],row["agent"],"claimed",{"attempt":row["attempts"]+1})
            return dict(c.execute("SELECT * FROM tasks WHERE id=?", (row["id"],)).fetchone())

    def log(self, task, event, detail):
        with self.connect() as c:
            self.event(c,task["id"],task["agent"],event,detail)

    def finish(self, task, result=None, error=None, retry=False):
        now = time.time()
        status = ("queued" if retry else "failed") if error else "done"
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            n = c.execute("UPDATE tasks SET status=?,result=?,error=?,lease=NULL,available=?,updated=? WHERE id=? AND status='running' AND lease=?",
                          (status,dump(result) if result is not None else None,error,now+10 if retry else now,now,task["id"],task["lease"])).rowcount
            if n != 1:
                raise RuntimeError("Lease já não pertence a este executor")
            self.event(c,task["id"],task["agent"],status,{"error":error,"evidence":result if not error else None})
            if result is not None and not error:
                c.execute("INSERT OR REPLACE INTO memory VALUES(?,?,?,?)",
                          (task["agent"],"last:"+task["kind"],dump(result),now))

    def catalog(self):
        with self.connect() as c:
            return [dict(r) for r in c.execute("SELECT * FROM products ORDER BY id LIMIT 100")]

    def import_catalog(self, entries):
        with self.connect() as c:
            for e in entries:
                c.execute("INSERT OR REPLACE INTO products VALUES(?,?,?,?,?)",
                          (e["id"],e["name"],e["url"],e["source"],int(e["sample"])))
            self.event(c,None,"atlas","catalog_import",{"count":len(entries)})

    def planned_ids(self):
        with self.connect() as c:
            completed=c.execute("SELECT result FROM tasks WHERE agent='luna' AND kind='plan' AND status='done'").fetchall()
            return {p["id"] for r in completed for p in json.loads(r["result"])["products"]}

    def task(self, idem):
        with self.connect() as c:
            row=c.execute("SELECT * FROM tasks WHERE idem=?", (idem,)).fetchone()
            if row is None: return None
            item=dict(row)
            if item["result"] is not None: item["result"]=json.loads(item["result"])
            return item

    def task_events(self, task_id, event):
        with self.connect() as c:
            return [json.loads(r["detail"]) for r in c.execute(
                "SELECT detail FROM events WHERE task=? AND event=? ORDER BY seq",(task_id,event))]

    def daily_dates(self):
        with self.connect() as c:
            return [json.loads(r["payload"])["date"] for r in c.execute(
                "SELECT payload FROM tasks WHERE kind='daily' AND agent='atlas' AND status='done'")]

    def integrity(self):
        with self.connect() as c:
            return c.execute("PRAGMA quick_check").fetchone()[0]=="ok"

    def snapshot(self):
        with self.connect() as c:
            tasks = [dict(r) for r in c.execute("SELECT id,kind,agent,status,attempts,updated,result,error FROM tasks ORDER BY updated DESC LIMIT 100")]
            for t in tasks:
                if t["result"]: t["result"] = json.loads(t["result"])
            events = [dict(r) for r in c.execute("SELECT * FROM events ORDER BY seq DESC LIMIT 100")]
            for e in events: e["detail"] = json.loads(e["detail"])
            memory = [dict(r) for r in c.execute("SELECT * FROM memory ORDER BY updated DESC LIMIT 50")]
            for m in memory: m["value"] = json.loads(m["value"])
            return {"version":"0.2.0","mode":"local-preview","agents":[
                {"id":a,"floor":f,"state":"working" if any(t["agent"]==a and t["status"]=="running" for t in tasks) else "queued" if any(t["agent"]==a and t["status"]=="queued" for t in tasks) else "idle"}
                for a,f in [("atlas","presidencia"),("luna","comercial"),("nexus","tecnologia"),("sentinel","auditoria")]],
                "tasks":tasks,"events":events,"memory":memory}
