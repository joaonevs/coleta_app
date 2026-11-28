import { useCallback, useEffect, useState } from "react";
import { api, ApiError, keyStore } from "./api";
import { RunsDock, RunsProvider, useRuns } from "./runs";
import type { Config, Stats } from "./types";
import { Badge, Button, Card, Field, Icon, useToast } from "./ui";
import { cx } from "./utils";
import { useHashRoute, usePoll } from "./hooks";
import Dashboard from "./pages/Dashboard";
import Sources from "./pages/Sources";
import Runs from "./pages/Runs";
import Documents from "./pages/Documents";
import Searches from "./pages/Searches";
import Verification from "./pages/Verification";
import DataPage from "./pages/Data";
import Assistant from "./pages/Assistant";
import Settings from "./pages/Settings";

const NAV: { id: string; label: string; icon: string }[] = [
  { id: "painel", label: "Painel", icon: "home" },
  { id: "fontes", label: "Fontes (URLs)", icon: "link" },
  { id: "execucoes", label: "Execuções", icon: "activity" },
  { id: "documentos", label: "Documentos", icon: "file" },
  { id: "pesquisas", label: "Pesquisas", icon: "search" },
  { id: "verificacao", label: "Verificação", icon: "shield" },
  { id: "dados", label: "Dados estatísticos", icon: "chart" },
  { id: "assistente", label: "Assistente IA", icon: "bot" },
  { id: "configuracoes", label: "Configurações", icon: "settings" },
];

function Login({ config, onDone, onReadOnly }: { config: Config | null; onDone: () => void; onReadOnly: () => void }) {
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true); setErr(null);
    keyStore.set(key.trim());
    try { await api.get("/api/v1/auth/check"); onDone(); }
    catch (ex) { keyStore.clear(); setErr(ex instanceof ApiError && ex.status === 401 ? "Chave incorreta." : ex instanceof ApiError && ex.status === 503 ? "O servidor não tem API_KEY configurada. Defina-a no arquivo .env e reinicie." : (ex as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div className="login">
      <Card className="login-card">
        <form className="col" onSubmit={submit}>
          <div className="row"><div className="brand-logo"><Icon name="chart" size={18} /></div><div><h2>Inteligência Pública</h2><div className="muted small">Coleta, verificação e consulta de informações públicas</div></div></div>
          <Field label="Chave de acesso" hint="É o valor de API_KEY do arquivo .env do servidor."><input type="password" autoFocus autoComplete="current-password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Cole aqui a chave" /></Field>
          {err && <div className="errorbox" role="alert"><Icon name="alert" /><span>{err}</span></div>}
          <Button variant="primary" type="submit" loading={busy} disabled={!key.trim()} icon="key">Entrar</Button>
          {config?.public_read && <Button type="button" variant="ghost" onClick={onReadOnly}>Entrar só para consultar (sem chave)</Button>}
        </form>
      </Card>
    </div>
  );
}

function Shell({ readonly, onLogout, onNeedKey }: { readonly: boolean; onLogout: () => void; onNeedKey: () => void }) {
  const [route, go] = useHashRoute();
  const [menu, setMenu] = useState(false);
  const [health, setHealth] = useState<boolean | null>(null);
  const [stats, setStats] = useState<Stats | null>(null);
  const [dark, setDark] = useState(document.documentElement.dataset.theme === "dark");
  const { active, version } = useRuns();

  const loadStats = useCallback(() => { api.get<Stats>("/api/v1/stats/overview").then(setStats).catch(() => {}); }, []);
  const ping = useCallback(() => { fetch("/health").then((r) => setHealth(r.ok)).catch(() => setHealth(false)); }, []);
  useEffect(() => { ping(); loadStats(); }, [ping, loadStats, version]);
  usePoll(() => { ping(); loadStats(); }, 20000);
  useEffect(() => { setMenu(false); window.scrollTo(0, 0); }, [route]);

  const toggleTheme = () => { const n = dark ? "light" : "dark"; document.documentElement.dataset.theme = n; localStorage.setItem("ip_theme", n); setDark(!dark); };
  const pending = stats?.totals.reviews_pending ?? 0;
  const page = (() => {
    switch (route) {
      case "fontes": return <Sources />;
      case "execucoes": return <Runs />;
      case "documentos": return <Documents />;
      case "pesquisas": return <Searches />;
      case "verificacao": return <Verification />;
      case "dados": return <DataPage />;
      case "assistente": return <Assistant />;
      case "configuracoes": return <Settings onLogout={onLogout} readonly={readonly} />;
      default: return <Dashboard go={go} stats={stats} reload={loadStats} />;
    }
  })();
  return (
    <div className="app">
      <aside className={cx("sidebar", menu && "open")}>
        <div className="brand"><div className="brand-logo"><Icon name="chart" size={18} /></div>Inteligência Pública</div>
        <nav className="nav" aria-label="Navegação principal">
          {NAV.map((n) => (
            <a key={n.id} href={`#/${n.id}`} className={cx((route === n.id || (n.id === "painel" && !NAV.some((x) => x.id === route))) && "active")}>
              <Icon name={n.icon} />{n.label}
              {n.id === "verificacao" && pending > 0 && <span className="count">{pending}</span>}
              {n.id === "execucoes" && active.length > 0 && <span className="count" style={{ background: "#2563eb" }}>{active.length}</span>}
            </a>
          ))}
        </nav>
        <div className="side-foot">Somente informações públicas.<br />Resultados são indicadores, não veredictos.</div>
      </aside>
      <div className="main">
        <header className="topbar">
          <button className="icon-btn menu-btn" aria-label="Abrir menu" onClick={() => setMenu(!menu)}><Icon name="menu" /></button>
          <span className="status-pill" title="Estado da API e do banco"><span className={cx("dot", health === true && "ok", health === false && "bad")} />{health === null ? "verificando…" : health ? "Sistema operante" : "API indisponível"}</span>
          <div className="right row gap-sm">
            {readonly && <Badge tone="warn">Somente leitura</Badge>}
            {readonly && <Button size="sm" icon="key" onClick={onNeedKey}>Inserir chave</Button>}
            <button className="icon-btn" aria-label={dark ? "Tema claro" : "Tema escuro"} title="Alternar tema" onClick={toggleTheme}><Icon name={dark ? "sun" : "moon"} /></button>
            <a className="icon-btn" href="/docs" target="_blank" rel="noreferrer" title="Documentação técnica da API (Swagger)" aria-label="Documentação da API"><Icon name="ext" /></a>
          </div>
        </header>
        <main className="content" id="conteudo">{page}</main>
      </div>
      <RunsDock onGo={() => go("execucoes")} />
    </div>
  );
}

export default function App() {
  const toast = useToast();
  const [config, setConfig] = useState<Config | null>(null);
  const [state, setState] = useState<"boot" | "login" | "app" | "readonly" | "offline">("boot");

  const boot = useCallback(async () => {
    try {
      const c = await api.get<Config>("/api/v1/config/public");
      setConfig(c);
      if (keyStore.get()) {
        try { await api.get("/api/v1/auth/check"); setState("app"); return; } catch (e) { if (!(e instanceof ApiError && (e.status === 401 || e.status === 503))) throw e; keyStore.clear(); }
      }
      setState("login");
    } catch { setState("offline"); }
  }, []);
  useEffect(() => { boot(); }, [boot]);
  useEffect(() => {
    const on = () => { if (state === "app" || state === "readonly") { toast("Acesso negado: informe a chave de acesso.", "warn"); keyStore.clear(); setState("login"); } };
    window.addEventListener("api-unauthorized", on);
    return () => window.removeEventListener("api-unauthorized", on);
  }, [state, toast]);

  if (state === "boot") return <div className="login"><div className="center muted"><span className="spinner lg" /> Conectando…</div></div>;
  if (state === "offline") return <div className="login"><Card className="login-card"><div className="col"><h2>Servidor indisponível</h2><p className="muted">Não foi possível falar com a API. Confira se ela está em execução (<code>docker compose up</code> ou <code>uvicorn</code>).</p><Button variant="primary" onClick={() => { setState("boot"); boot(); }}>Tentar novamente</Button></div></Card></div>;
  if (state === "login") return <Login config={config} onDone={() => setState("app")} onReadOnly={() => setState("readonly")} />;
  return (
    <RunsProvider enabled>
      <Shell readonly={state === "readonly"} onLogout={() => { keyStore.clear(); setState("login"); }} onNeedKey={() => setState("login")} />
    </RunsProvider>
  );
}
