import { api } from "../api";
import { BarChart, HBars } from "../charts";
import { RunCard, useRuns } from "../runs";
import type { Stats } from "../types";
import { Button, Card, Empty, Icon, Spinner, useToast } from "../ui";
import { CLAIM_STATUS_LABEL, fmtNum } from "../utils";
import { ApiError } from "../api";
import { useState } from "react";

function Stat({ icon, num, label, onClick, tone }: { icon: string; num: number | string; label: string; onClick?: () => void; tone?: string }) {
  return (
    <button className="card stat" style={{ textAlign: "left", cursor: onClick ? "pointer" : "default", font: "inherit", color: "inherit" }} onClick={onClick}>
      <div className="ico" style={tone ? { background: tone, color: "#fff" } : undefined}><Icon name={icon} /></div>
      <div className="num">{typeof num === "number" ? fmtNum(num) : num}</div><div className="lbl">{label}</div>
    </button>
  );
}

export default function Dashboard({ go, stats, reload }: { go: (r: string) => void; stats: Stats | null; reload: () => void }) {
  const { track } = useRuns();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!stats) return <Spinner label="Carregando painel…" />;
  const t = stats.totals;
  const collectAll = async () => {
    setBusy(true);
    try { await api.post("/api/v1/collection/run", {}); toast("Coleta iniciada. Acompanhe o progresso no canto da tela.", "success"); track(); reload(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Falha ao iniciar", "danger"); }
    finally { setBusy(false); }
  };
  const days = stats.documents_by_day.map((d) => ({ label: d.date.slice(8, 10) + "/" + d.date.slice(5, 7), value: d.count }));
  const claims = Object.entries(stats.claims_by_status).map(([k, v]) => ({ label: CLAIM_STATUS_LABEL[k] ?? k, value: v })).sort((a, b) => b.value - a.value);
  const first = t.sources === 0;
  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Painel</h1><p>Visão geral da coleta, da verificação e dos dados.</p></div>
        <Button variant="primary" icon="play" loading={busy} onClick={collectAll} disabled={t.sources_active === 0}>Coletar todas as fontes agora</Button>
      </div>
      {first && (
        <div className="notice" style={{ marginBottom: 16 }}>
          <Icon name="sparkles" /><div><strong>Comece cadastrando uma fonte.</strong> Cole a URL de um site, feed RSS ou portal em <a href="#/fontes">Fontes (URLs)</a>; o sistema detecta o tipo, coleta e mostra o progresso em tempo real. Depois, pergunte ao <a href="#/assistente">Assistente IA</a> sobre o que foi coletado.</div>
        </div>
      )}
      <div className="grid g4" style={{ marginBottom: 16 }}>
        <Stat icon="file" num={t.documents} label="Documentos coletados" onClick={() => go("documentos")} />
        <Stat icon="link" num={`${fmtNum(t.sources_active)} / ${fmtNum(t.sources)}`} label={t.sources_failing ? `Fontes ativas (${t.sources_failing} com falha)` : "Fontes ativas / cadastradas"} onClick={() => go("fontes")} tone={t.sources_failing ? "#d97706" : undefined} />
        <Stat icon="shield" num={t.claims} label="Afirmações registradas" onClick={() => go("verificacao")} />
        <Stat icon="eye" num={t.reviews_pending} label="Revisões pendentes" onClick={() => go("verificacao")} tone={t.reviews_pending ? "#dc2626" : undefined} />
      </div>
      <div className="grid g-main">
        <Card title="Documentos coletados nos últimos 14 dias"><BarChart data={days} /></Card>
        <Card title="Afirmações por situação">{claims.length ? <HBars data={claims} /> : <Empty icon="shield" title="Nenhuma afirmação ainda">Extraia afirmações de um documento na aba Documentos.</Empty>}</Card>
      </div>
      <div className="grid g-main" style={{ marginTop: 16 }}>
        <Card title="Últimas execuções" actions={<Button size="sm" variant="ghost" onClick={() => go("execucoes")}>Ver todas</Button>}>
          {stats.recent_runs.length ? <div className="col">{stats.recent_runs.slice(0, 4).map((r) => <RunCard key={r.id} run={r} />)}</div> : <Empty icon="activity" title="Nenhuma execução ainda">Quando você coletar uma fonte, o histórico aparece aqui.</Empty>}
        </Card>
        <Card title="Dados estatísticos">
          <div className="col">
            <div className="row between"><span className="muted">Séries no catálogo</span><b>{fmtNum(t.series)}</b></div>
            <div className="row between"><span className="muted">Com valores baixados</span><b>{fmtNum(t.series_with_values)}</b></div>
            <div className="row between"><span className="muted">Temas</span><b>{fmtNum(t.themes)}</b></div>
            <Button onClick={() => go("dados")} icon="chart">Abrir dados estatísticos</Button>
            <div className="divider" style={{ margin: "4px 0" }} />
            <Button onClick={() => go("assistente")} icon="bot">Perguntar ao assistente</Button>
          </div>
        </Card>
      </div>
    </>
  );
}
