import json
from datetime import datetime, timezone, timedelta
from .brain import BrainError
from .supervision import audit, diagnose, summarize

class PolicyError(ValueError): pass

class Tower:
    def __init__(self, store, brain):
        self.store,self.brain = store,brain

    def daily(self, date=None):
        day = date or datetime.now(timezone(timedelta(hours=-3))).date().isoformat()
        datetime.strptime(day,"%Y-%m-%d")
        return self.store.enqueue("daily","atlas",{"date":day}, "daily:"+day)

    def reconcile(self):
        # Derived from durable state; re-running after a crash is safe.
        for date in self.store.daily_dates():
            plan=self.store.task("plan:"+date)
            if not plan or plan["status"] not in ("done","failed"): continue
            self.store.enqueue("audit","sentinel",{"date":date},"audit:"+date)
            audit_task=self.store.task("audit:"+date)
            if audit_task["status"] not in ("done","failed"): continue
            self.store.enqueue("diagnose","nexus",{"date":date},"diagnose:"+date)
            tech=self.store.task("diagnose:"+date)
            if tech["status"] not in ("done","failed"): continue
            self.store.enqueue("report","atlas",{"date":date},"report:"+date)

    def run_once(self):
        self.reconcile()
        t=self.store.claim()
        if not t: return False
        try:
            payload=json.loads(t["payload"])
            if t["kind"]=="daily" and t["agent"]=="atlas":
                child=self.store.enqueue("plan","luna",payload,"plan:"+payload["date"])
                result={"delegated_task":child,"meaning":"Tarefa delegada, não concluída pela Luna","external_actions":0}
            elif t["kind"]=="plan" and t["agent"]=="luna":
                result=self.plan(t,payload)
            elif t["kind"]=="audit" and t["agent"]=="sentinel":
                result=audit(self.store,payload["date"])
            elif t["kind"]=="diagnose" and t["agent"]=="nexus":
                result=diagnose(self.store,payload["date"])
            elif t["kind"]=="report" and t["agent"]=="atlas":
                result=summarize(self.store,payload["date"])
            else:
                raise PolicyError("Tarefa não autorizada")
            self.store.finish(t,result=result)
        except (BrainError,PolicyError) as e:
            self.store.finish(t,error=str(e),retry=isinstance(e,BrainError) and t["attempts"]<2)
        except Exception as e:
            self.store.finish(t,error="Falha interna: "+type(e).__name__)
        return True

    def plan(self,t,payload):
        ctx={"goal":"Planejar conteúdo Shopee (5 produtos, 3 vídeos por produto), sem executar publicações","date":payload["date"]}
        catalog=None
        for step in range(4):
            d=self.brain.decide(ctx)
            if not isinstance(d,dict): raise PolicyError("Decisão inválida")
            action=d.get("action")
            self.store.log(t,"decision",{"step":step+1,"action":action if isinstance(action,str) else "invalid","brain":self.brain.mode})
            if action=="catalog" and catalog is None and set(d)=={"action"}:
                used=self.store.planned_ids()
                catalog=[p for p in self.store.catalog() if p["id"] not in used and (self.brain.mode=="demo" or not p["sample"])]
                # Prevent identical links in a batch; short-link aliases are not resolved.
                catalog=list({p["url"]:p for p in reversed(catalog)}.values())
                catalog.sort(key=lambda p:p["id"])
                # Restrict model input; provenance/URLs stay outside prompt.
                ctx["catalog"]=[{"id":p["id"],"name":p["name"][:120]} for p in catalog[:30]]
                catalog=catalog[:30]
                self.store.log(t,"tool_catalog",{"count":len(catalog),"products":catalog})
            elif action=="finish" and catalog is not None and set(d)=={"action","ids"}:
                ids=d["ids"]
                if not isinstance(ids,list) or len(ids)>5 or any(not isinstance(i,str) for i in ids) or len(set(ids))!=len(ids):
                    raise PolicyError("IDs inválidos ou acima do limite")
                by_id={p["id"]:p for p in catalog}
                if any(i not in by_id for i in ids): raise PolicyError("Produto não encontrado na evidência")
                chosen=[by_id[i] for i in ids]
                if not chosen: raise PolicyError("Catálogo vazio ou sem seleção; importe produtos primeiro")
                return {"brain":self.brain.mode,"date":payload["date"],"products":[
                    {"id":p["id"],"name":p["name"],"url":p["url"],"source":p["source"],"sample":bool(p["sample"]),
                     "drafts":[{"angle":a,"status":"planned_only"} for a in ["demonstração","benefício a verificar","uso cotidiano"]]}
                    for p in chosen],"draft_count":len(chosen)*3,"target":15,
                    "gap":15-len(chosen)*3,"external_actions":0,"publication_status":"not_attempted",
                    "note":"Planejamento local; não verifica tendências, estoque, vendas ou preço. Nenhum vídeo criado."}
            else:
                raise PolicyError("Ferramenta ou sequência não autorizada")
        raise PolicyError("Limite de decisões excedido")
