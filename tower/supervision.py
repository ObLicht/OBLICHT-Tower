"""Deterministic, read-only supervisory agents; never execute external tools."""
def audit(store, day):
    plan=store.task("plan:"+day)
    issues=[]
    if not plan or plan["status"]!="done":
        return {"date":day,"verdict":"blocked","issues":["Planejamento não concluído"],
                "plan_task":plan["id"] if plan else None,"verified_drafts":0,"external_actions":0}
    r=plan["result"]
    try:
        observations=store.task_events(plan["id"],"tool_catalog")
        evidence=observations[-1].get("products",[]) if observations else []
        catalog={p["id"]:p for p in evidence}
        items=r["products"]
        ids=[p["id"] for p in items]
        urls=[p["url"] for p in items]
        if not 1<=len(items)<=5 or len(ids)!=len(set(ids)) or len(urls)!=len(set(urls)):
            issues.append("Quantidade ou duplicação de produtos")
        for p in items:
            original=catalog.get(p["id"])
            if not original or any(p[k]!=original[k] for k in ("name","url","source","sample")):
                issues.append("Produto sem evidência de catálogo: "+p["id"])
            if len(p["drafts"])!=3 or any(d["status"]!="planned_only" for d in p["drafts"]):
                issues.append("Variações inválidas: "+p["id"])
        if r["draft_count"]!=len(items)*3 or r["target"]!=15 or r["gap"]!=15-len(items)*3:
            issues.append("Contagem inconsistente")
        if r["publication_status"]!="not_attempted" or r["external_actions"]!=0:
            issues.append("Alegação externa não permitida")
        if r["brain"]!="demo" and any(p["sample"] for p in items):
            issues.append("Amostra sintética no modo real")
        if r["date"]!=day: issues.append("Data incompatível")
        count=len(items)*3 if not issues else 0
        verdict="rejected" if issues else ("partial" if count<15 else "approved_preview")
        return {"date":day,"verdict":verdict,"issues":issues,"plan_task":plan["id"],
                "verified_drafts":count,"brain":r["brain"],"sample_count":sum(bool(p["sample"]) for p in items),
                "external_actions":0,"verified_scope":"consistência local, não valida vendas, links ou arquivos de vídeo"}
    except (KeyError,TypeError,ValueError,IndexError):
        return {"date":day,"verdict":"rejected","issues":["Estrutura de evidência inválida"],
                "plan_task":plan["id"],"verified_drafts":0,"external_actions":0}

def diagnose(store, day):
    plan=store.task("plan:"+day)
    audit_task=store.task("audit:"+day)
    audit_result=audit_task["result"] if audit_task and audit_task["status"]=="done" else {}
    audit_result=audit_result or {}
    checks={"sqlite_quick_check":store.integrity(),"plan_completed":bool(plan and plan["status"]=="done"),
            "audit_completed":bool(audit_task and audit_task["status"]=="done")}
    actions=[]
    if not checks["sqlite_quick_check"]: actions.append("Verificar e restaurar backup SQLite com revisão humana")
    if plan and plan["status"]=="failed":
        if "Ollama" in (plan["error"] or ""): actions.append("Verificar serviço e modelo Ollama local; sem fallback pago")
        else: actions.append("Revisar erro e importar catálogo autorizado quando necessário")
    if audit_result.get("verdict") in ("rejected","partial","blocked"):
        actions.append("Conferir evidência, catálogo e pendências antes de aceitar planejamento")
    if not checks["audit_completed"]: actions.append("Inspecionar falha do auditor")
    expired=store.task_events(plan["id"],"lease_expired") if plan else []
    return {"date":day,"checks":checks,"recommendations":actions,"status":"needs_review" if actions else "healthy_preview",
            "recovered_leases":len(expired),"external_actions":0,
            "scope":"Diagnóstico local. Recuperação de leases é automática na fila; sem alterações em n8n, serviços ou permissões."}

def summarize(store, day):
    stages={k:store.task(k+":"+day) for k in ("plan","audit","diagnose")}
    audit_task=stages["audit"]
    audit_result=(audit_task["result"] or {}) if audit_task and audit_task["status"]=="done" else {}
    tech=stages["diagnose"]
    tech_result=(tech["result"] or {}) if tech and tech["status"]=="done" else {}
    reviewed=audit_result.get("verdict") in ("approved_preview","partial")
    drafts=audit_result.get("verified_drafts",0) if reviewed else 0
    status="preview_complete" if audit_result.get("verdict")=="approved_preview" and tech_result.get("status")=="healthy_preview" else "needs_review"
    return {"date":day,"status":status,"planned_verified":drafts,"remaining_plans":15-drafts,
            "videos_generated":0,"videos_published":0,"external_actions":0,
            "sample_count":audit_result.get("sample_count",0),"brain":audit_result.get("brain","unavailable"),
            "stages":{k:{"task":v["id"],"status":v["status"]} if v else None for k,v in stages.items()},
            "audit_verdict":audit_result.get("verdict","unavailable"),"recommendations":tech_result.get("recommendations",[]),
            "scope":"Relatório de planejamento local; publicação não executada."}
