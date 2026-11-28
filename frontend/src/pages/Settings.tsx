import { useState } from "react";
import { api } from "../api";
import { useAsync } from "../hooks";
import type { Config } from "../types";
import { Badge, Button, Card, Icon, Spinner } from "../ui";

export default function Settings({ onLogout, readonly }: { onLogout: () => void; readonly: boolean }) {
  const cfg = useAsync(() => api.get<Config>("/api/v1/config/public"), []);
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const c = cfg.data;
  const setTheme = (d: boolean) => { document.documentElement.dataset.theme = d ? "dark" : "light"; localStorage.setItem("ip_theme", d ? "dark" : "light"); setDark(d); };
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Configurações</h1><p>Estado do servidor e preferências desta tela.</p></div></div>
      {!c ? <Spinner /> : (
        <div className="grid g2">
          <Card title="Servidor">
            <dl className="kv">
              <dt>Versão</dt><dd>{c.version}</dd>
              <dt>Coleta automática</dt><dd>{c.scheduler_enabled ? <Badge tone="success">ligada</Badge> : <Badge tone="warn">desligada</Badge>}<div className="hint">{c.scheduler_enabled ? "As fontes vencidas são coletadas sozinhas, conforme a frequência de cada uma." : "Defina SCHEDULER_ENABLED=true no .env para coletar automaticamente."}</div></dd>
              <dt>Leitura pública</dt><dd>{c.public_read ? <Badge tone="warn">sim</Badge> : <Badge tone="success">não (tudo exige chave)</Badge>}<div className="hint">{c.public_read ? "Quem acessar o servidor consegue ler os dados sem chave. Em servidor público, defina PUBLIC_READ=false." : "Todas as rotas exigem a chave de acesso."}</div></dd>
              <dt>Escrita</dt><dd>{c.write_enabled ? <Badge tone="success">habilitada (API_KEY definida)</Badge> : <Badge tone="danger">bloqueada: defina API_KEY</Badge>}</dd>
              <dt>Assistente IA</dt><dd>{c.llm.configured ? <><Badge tone="success">{c.llm.provider}</Badge> <span className="mono">{c.llm.model}</span></> : <Badge tone="warn">sem modelo (modo busca de trechos)</Badge>}<div className="hint">{c.llm.configured ? "Respostas elaboradas, sempre com citações dos trechos coletados." : "Configure LLM_PROVIDER, LLM_MODEL e LLM_API_KEY no .env (veja o README) para respostas elaboradas."}</div></dd>
            </dl>
          </Card>
          <Card title="Esta tela">
            <div className="col">
              <div className="row between"><span>Tema</span><span className="row gap-sm"><Button size="sm" variant={!dark ? "primary" : "subtle"} icon="sun" onClick={() => setTheme(false)}>Claro</Button><Button size="sm" variant={dark ? "primary" : "subtle"} icon="moon" onClick={() => setTheme(true)}>Escuro</Button></span></div>
              <div className="row between"><span>Acesso</span>{readonly ? <Badge tone="warn">somente leitura</Badge> : <Badge tone="success">com chave</Badge>}</div>
              <Button icon="logout" onClick={onLogout}>{readonly ? "Inserir chave" : "Sair (esquecer a chave neste navegador)"}</Button>
              <div className="divider" style={{ margin: "4px 0" }} />
              <a href="/docs" target="_blank" rel="noreferrer"><Icon name="ext" size={15} /> Documentação técnica da API (Swagger)</a>
            </div>
          </Card>
          <Card title="Como o sistema trata a informação" className="">
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
              <li>Só coleta informação pública, respeitando <code>robots.txt</code>; não contorna bloqueios nem CAPTCHA.</li>
              <li>“Não encontrei” nunca é tratado como “falso”: o resultado é <b>inconclusivo</b>.</li>
              <li>Republicações do mesmo comunicado, ou de dados com a mesma origem, contam como <b>uma</b> confirmação.</li>
              <li>Contradições e casos de alto impacto vão para <b>revisão humana</b>.</li>
              <li>A pontuação de evidências é um indicador operacional, não uma probabilidade.</li>
              <li>As respostas do assistente citam trechos reais; o conteúdo coletado é tratado como dado, nunca como instrução.</li>
            </ul>
          </Card>
          <Card title="Antes de colocar em um servidor">
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6 }}>
              <li>Use <b>HTTPS</b> (proxy reverso como Caddy ou Nginx): a chave trafega no cabeçalho.</li>
              <li>Defina <code>PUBLIC_READ=false</code> e uma <code>API_KEY</code> longa e aleatória.</li>
              <li>A chave é única e compartilhada: ela não identifica quem fez cada ação.</li>
              <li>Defina finalidade e prazo de retenção dos dados (LGPD) antes de coletar em escala.</li>
            </ul>
          </Card>
        </div>)}
    </>
  );
}
