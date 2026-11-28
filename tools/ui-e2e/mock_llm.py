"""Servidor falso compatível com OpenAI, só para testar a interface do assistente."""
import json, re
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        user = body["messages"][-1]["content"]
        q = user.split("PERGUNTA DO USUÁRIO:")[-1].strip().lower()
        ids = re.findall(r'<trecho id="([DS]\d+)">', user)
        if "orçamento" in q or "orcamento" in q or not ids:
            out = {"answer": "Não encontrei isso nos trechos coletados.", "used_passages": [], "sufficient": False,
                   "missing": "dados oficiais de orçamento", "suggested_sites": [
                       {"name": "GitHub", "url": "https://github.com/", "reason": "Plataforma de código aberto (exemplo acessível)"},
                       {"name": "Portal Inventado", "url": "https://portal-que-nao-existe-xyz.invalid/", "reason": "deve ser descartado"},
                       {"name": "Rede interna", "url": "http://192.168.0.1/admin", "reason": "deve ser descartado"}]}
        else:
            out = {"answer": f"Com base na documentação coletada, há pacotes relacionados ao tema [{ids[0]}]. " + (f"Outro trecho relevante também aparece [{ids[1]}]." if len(ids) > 1 else "") + " Veja as fontes abaixo.",
                   "used_passages": ids[:2], "sufficient": True, "missing": None, "suggested_sites": []}
        resp = {"model": "modelo-falso-1", "choices": [{"message": {"content": json.dumps(out, ensure_ascii=False)}}], "usage": {"prompt_tokens": 321, "completion_tokens": 45}}
        data = json.dumps(resp).encode()
        self.send_response(200); self.send_header("content-type", "application/json"); self.send_header("content-length", str(len(data))); self.end_headers(); self.wfile.write(data)

HTTPServer(("127.0.0.1", 9999), H).serve_forever()
