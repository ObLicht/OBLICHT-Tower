import json
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from pathlib import Path
from unittest.mock import patch
from tower.store import Store
from tower.agents import Tower
from tower.brain import DemoBrain, BrainError, Ollama
from tower.api import make_server
from tower.__main__ import validate_catalog

ROOT=Path(__file__).resolve().parents[1]

class BadBrain:
    mode="test"
    def __init__(self,actions): self.actions=iter(actions)
    def decide(self,ctx): return next(self.actions)

class BrokenBrain:
    mode="test"
    def decide(self,ctx): raise BrainError("local unavailable")

class TestTower(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.db=Path(self.temp.name)/"tower.sqlite3"
        self.store=Store(self.db)
        self.store.import_catalog(validate_catalog(json.loads((ROOT/"examples/catalog.demo.json").read_text())))
        self.t=Tower(self.store,DemoBrain())
    def tearDown(self): self.temp.cleanup()
    def execute(self,brain=None,date="2026-12-17"):
        t=Tower(self.store,brain or DemoBrain())
        t.daily(date); self.assertTrue(t.run_once()); self.assertTrue(t.run_once())
        return next(x for x in self.store.snapshot()["tasks"] if x["kind"]=="plan")
    def test_pipeline_and_memory(self):
        task=self.execute()
        self.assertEqual(task["status"],"done")
        r=task["result"]
        self.assertEqual(r["draft_count"],15)
        self.assertEqual(r["external_actions"],0)
        self.assertTrue(all(p["sample"] for p in r["products"]))
        snapshot=Store(self.db).snapshot()
        self.assertEqual(len(snapshot["memory"]),2)
        self.assertTrue(any(e["event"]=="tool_catalog" for e in snapshot["events"]))
        for _ in range(3): self.assertTrue(self.t.run_once())
        self.assertFalse(self.t.run_once())
        report=self.store.task("report:2026-12-17")["result"]
        self.assertEqual(report["planned_verified"],15)
        self.assertEqual(report["videos_published"],0)
        self.assertEqual(report["status"],"preview_complete")
        self.assertEqual(len(self.store.snapshot()["memory"]),5)
    def test_idempotency(self):
        self.assertEqual(self.t.daily("2026-12-17"),self.t.daily("2026-12-17"))
        self.assertEqual(len(self.store.snapshot()["tasks"]),1)
        self.t.run_once()
        with self.assertRaises(ValueError): self.store.enqueue("daily","atlas",{"date":"other"},"daily:2026-12-17")
    def test_no_repeat(self):
        self.execute()
        self.t.daily("2026-12-18")
        for _ in range(12):
            if not self.t.run_once(): break
        plans=[t for t in self.store.snapshot()["tasks"] if t["kind"]=="plan"]
        self.assertEqual({t["status"] for t in plans},{"done","failed"})
    def test_forbidden_action(self):
        t=self.execute(BadBrain([{"action":"publish"}]))
        self.assertEqual(t["status"],"failed")
        self.assertIn("não autorizada",t["error"])
    def test_invented_product(self):
        t=self.execute(BadBrain([{"action":"catalog"},{"action":"finish","ids":["fake"]}]))
        self.assertEqual(t["status"],"failed")
        self.assertIn("evidência",t["error"])
    def test_duplicate_ids(self):
        t=self.execute(BadBrain([{"action":"catalog"},{"action":"finish","ids":["demo-01","demo-01"]}]))
        self.assertEqual(t["status"],"failed")
    def test_retry_cap(self):
        t=self.execute(BrokenBrain())
        self.assertEqual(t["status"],"queued")
        with self.store.connect() as c: c.execute("UPDATE tasks SET available=0 WHERE status='queued'")
        Tower(self.store,BrokenBrain()).run_once()
        task=next(x for x in self.store.snapshot()["tasks"] if x["kind"]=="plan")
        self.assertEqual((task["status"],task["attempts"]),("failed",2))
    def test_stale_lease(self):
        self.t.daily("2026-12-17")
        first=self.store.claim()
        self.assertIsNone(self.store.claim())
        with self.store.connect() as c: c.execute("UPDATE tasks SET updated=0 WHERE status='running'")
        second=self.store.claim()
        self.assertNotEqual(first["lease"],second["lease"])
        with self.assertRaises(RuntimeError): self.store.finish(first,result={})
        self.store.finish(second,result={"test":True})
    def test_invalid_catalog(self):
        with self.assertRaises(ValueError):
            validate_catalog([{"id":"1","name":"x","url":"https://evil.example","source":"x","sample":False}])
    def test_ollama_cloud_denied(self):
        with self.assertRaises(ValueError): Ollama("model:cloud")
    def test_ollama_contract(self):
        brain=Ollama("qwen2.5:1.5b")
        class Resp:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,n): return b'{"message":{"content":"{\\"action\\":\\"catalog\\"}"}}'
        with patch.object(brain.opener,"open",return_value=Resp()) as req:
            self.assertEqual(brain.decide({}),{"action":"catalog"})
            request=req.call_args.args[0]
            self.assertEqual(request.full_url,"http://127.0.0.1:11434/api/chat")
            self.assertFalse(json.loads(request.data)["stream"])
    def test_api(self):
        token="a"*40
        server=make_server(self.t,token,0)
        thread=threading.Thread(target=server.serve_forever,daemon=True); thread.start()
        base=f"http://127.0.0.1:{server.server_port}"
        try:
            with self.assertRaises(urllib.error.HTTPError) as err:
                urllib.request.urlopen(base+"/v1/state")
            self.assertEqual(err.exception.code,401)
            def post(path):
                req=urllib.request.Request(base+path,data=b"{}",headers={"Authorization":"Bearer "+token,"Content-Type":"application/json"})
                with urllib.request.urlopen(req) as r: return r.status,json.load(r)
            status,r1=post("/v1/daily"); _,r2=post("/v1/daily")
            self.assertEqual(status,202);self.assertEqual(r1["task"],r2["task"])
            with self.assertRaises(urllib.error.HTTPError) as err: post("/v1/publish")
            self.assertEqual(err.exception.code,404)
            req=urllib.request.Request(base+"/v1/state",headers={"Authorization":"Bearer "+token})
            with urllib.request.urlopen(req) as r: self.assertEqual(json.load(r)["tasks"][0]["status"],"queued")
        finally:
            server.shutdown();server.server_close();thread.join()

    def finish_work(self):
        for _ in range(20):
            if not self.t.run_once(): return
        self.fail("Fila não terminou")
    def test_four_agents_resume_after_restart(self):
        self.execute()
        self.t=Tower(Store(self.db),DemoBrain())
        self.finish_work()
        self.assertEqual(len(self.store.snapshot()["tasks"]),5)
        self.assertEqual({a["id"] for a in self.store.snapshot()["agents"]},{"atlas","luna","nexus","sentinel"})
        self.t.reconcile(); self.t.reconcile()
        self.assertEqual(len(self.store.snapshot()["tasks"]),5)
        self.assertEqual(self.store.task("audit:2026-12-17")["result"]["verdict"],"approved_preview")
    def test_failed_plan_audited_and_reported(self):
        self.execute(BadBrain([{"action":"publish"}]))
        self.finish_work()
        self.assertEqual(self.store.task("audit:2026-12-17")["result"]["verdict"],"blocked")
        self.assertEqual(self.store.task("diagnose:2026-12-17")["result"]["status"],"needs_review")
        r=self.store.task("report:2026-12-17")["result"]
        self.assertEqual((r["status"],r["planned_verified"],r["videos_published"]),("needs_review",0,0))
    def test_tampered_evidence_rejected(self):
        p=self.execute()
        r=p["result"]; r["products"][0]["name"]="invented"
        with self.store.connect() as c:
            c.execute("UPDATE tasks SET result=? WHERE id=?",(json.dumps(r),p["id"]))
        self.finish_work()
        self.assertEqual(self.store.task("audit:2026-12-17")["result"]["verdict"],"rejected")
        self.assertEqual(self.store.task("report:2026-12-17")["result"]["planned_verified"],0)
    def test_partial_catalog(self):
        with self.store.connect() as c: c.execute("DELETE FROM products WHERE id!='demo-01'")
        self.execute()
        self.finish_work()
        self.assertEqual(self.store.task("audit:2026-12-17")["result"]["verdict"],"partial")
        r=self.store.task("report:2026-12-17")["result"]
        self.assertEqual((r["planned_verified"],r["remaining_plans"]),(3,12))
    def test_duplicate_urls_not_selected(self):
        with self.store.connect() as c: c.execute("UPDATE products SET url='https://example.invalid/demo-01'")
        self.execute(); self.finish_work()
        self.assertEqual(self.store.task("report:2026-12-17")["result"]["planned_verified"],3)
    def test_real_brain_excludes_synthetic(self):
        brain=BadBrain([{"action":"catalog"},{"action":"finish","ids":["demo-01"]}])
        brain.mode="ollama"
        r=self.execute(brain)
        self.assertEqual(r["status"],"failed")
    def test_recovery_audited_by_nexus(self):
        self.t.daily("2026-12-17")
        self.t.run_once()
        lease=self.store.claim()
        with self.store.connect() as c: c.execute("UPDATE tasks SET updated=0 WHERE id=?",(lease["id"],))
        self.finish_work()
        self.assertEqual(self.store.task("diagnose:2026-12-17")["result"]["recovered_leases"],1)
        self.assertTrue(any(e["agent"]=="nexus" and e["event"]=="lease_expired" for e in self.store.snapshot()["events"]))

    def test_doctor_local_only(self):
        from tower.doctor import inspect
        class Response:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self,n): return b'{"models":[{"name":"qwen2.5:1.5b"}]}'
        class Opener:
            def __init__(self): self.calls=[]
            def open(self,url,timeout):
                self.calls.append(url)
                return Response()
        opener=Opener()
        r=inspect("qwen2.5:1.5b",self.store,opener)
        self.assertTrue(r["model_listed"])
        self.assertEqual(opener.calls,["http://127.0.0.1:11434/api/tags","http://127.0.0.1:5678/healthz"])
        self.assertEqual(r["external_actions"],0)
    def test_n8n_isolated(self):
        wf=json.loads((ROOT/"integrations/n8n-tower-preview.json").read_text())
        self.assertFalse(wf["active"])
        self.assertEqual({n["type"] for n in wf["nodes"]},{"n8n-nodes-base.manualTrigger","n8n-nodes-base.httpRequest"})
        self.assertEqual(wf["nodes"][1]["parameters"]["url"],"http://127.0.0.1:8765/v1/daily")

if __name__=="__main__": unittest.main()
