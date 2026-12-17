"""Read-only local preflight. No service is installed, launched or modified."""
import json
import shutil
import sys
import urllib.request
from .brain import NoRedirect

def inspect(model, store, opener=None):
    opener=opener or urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def probe(url):
        try:
            with opener.open(url,timeout=3) as response:
                return True, response.read(128000)
        except Exception:
            return False,b""
    ok,body=probe("http://127.0.0.1:11434/api/tags")
    installed=False
    if ok:
        try:
            installed=any(m.get("name")==model or m.get("model")==model for m in json.loads(body)["models"])
        except (TypeError,ValueError,KeyError,AttributeError):
            pass
    n8n,_=probe("http://127.0.0.1:5678/healthz")
    return {"python":sys.version.split()[0],"sqlite_ok":store.integrity(),"ollama_cli":bool(shutil.which("ollama")),
            "ollama_api_reachable":ok,"requested_model":model,"model_listed":installed,
            "n8n_health_reachable":n8n,"external_actions":0,
            "note":"Apenas sondagem local; modelo listado não prova inferência nem configuração cloud desativada. Nenhum workflow consultado ou alterado."}
