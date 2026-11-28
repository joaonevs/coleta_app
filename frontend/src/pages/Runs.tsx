import { useState } from "react";
import { api, ApiError, qs } from "../api";
import { useAsync } from "../hooks";
import { RunCard, useRuns } from "../runs";
import type { Page, Run } from "../types";
import { Badge, Button, Card, Drawer, Empty, ErrorBox, Spinner, useToast } from "../ui";
import { fmtDate, fmtDuration, fmtNum, KIND_LABEL, RUN_STATUS_LABEL, runTone } from "../utils";

export default function Runs() {
  const { active, version, track } = useRuns();
  const toast = useToast();
  const [kind, setKind] = useState("");
  const [open, setOpen] = useState<Run | null>(null);
  const [offset, setOffset] = useState(0);
  const LIMIT = 15;
  const hist = useAsync(() => api.get<Page<Run>>(`/api/v1/runs${qs({ active: false, kind, limit: LIMIT, offset })}`), [kind, offset, version]);
  const cancel = async (r: Run) => {
    try { await api.post(`/api/v1/runs/${r.id}/cancel`); toast("Cancelamento solicitado. A tarefa para no próximo passo.", "info"); track(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); }
  };
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Execuções</h1><p>Acompanhe coletas, descobertas e sincronizações em tempo real, de 0 a 100%.</p></div></div>
      <Card title={`Em andamento (${active.length})`} className="">
        {!active.length ? <Empty icon="activity" title="Nada em execução agora">Inicie uma coleta em <a href="#/fontes">Fontes</a>. O progresso aparece aqui e no canto da tela.</Empty>
          : <div className="col">{active.map((r) => <RunCard key={r.id} run={r} onCancel={cancel} onOpen={setOpen} />)}</div>}
      </Card>
      <div style={{ height: 18 }} />
      <Card title="Histórico" actions={<select value={kind} onChange={(e) => { setKind(e.target.value); setOffset(0); }} aria-label="Filtrar por tipo" style={{ width: 190 }}><option value="">Todos os tipos</option>{Object.entries(KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>} pad={false}>
        {hist.loading && !hist.data ? <Spinner /> : hist.error ? <div className="card-body"><ErrorBox message={hist.error} onRetry={hist.reload} /></div> : !hist.data?.items.length ? <Empty icon="clock" title="Sem histórico ainda" /> : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>#</th><th>Tipo</th><th>Situação</th><th>Início</th><th>Duração</th><th>Novos</th><th>Sem mudança</th><th>Erros</th><th /></tr></thead>
              <tbody>{hist.data.items.map((r) => (
                <tr key={r.id} className="click" onClick={() => setOpen(r)}>
                  <td className="muted">{r.id}</td><td><b>{KIND_LABEL[r.kind] ?? r.kind}</b></td>
                  <td><Badge tone={runTone(r.status)}>{RUN_STATUS_LABEL[r.status] ?? r.status}</Badge></td>
                  <td className="small">{fmtDate(r.started_at ?? r.created_at)}</td><td className="small">{fmtDuration(r.started_at, r.finished_at)}</td>
                  <td>{fmtNum(r.items_new)}</td><td>{fmtNum(r.items_unchanged)}</td><td style={r.items_failed ? { color: "var(--danger)", fontWeight: 700 } : undefined}>{fmtNum(r.items_failed)}</td>
                  <td className="muted small">ver detalhes</td>
                </tr>))}</tbody>
            </table></div>
            <div className="pager"><span>{offset + 1}–{Math.min(offset + LIMIT, hist.data.total)} de {hist.data.total}</span><Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Anterior</Button><Button size="sm" disabled={offset + LIMIT >= hist.data.total} onClick={() => setOffset(offset + LIMIT)}>Próxima</Button></div>
          </>)}
      </Card>
      <Drawer open={!!open} onClose={() => setOpen(null)} title={open ? `${KIND_LABEL[open.kind] ?? open.kind} #${open.id}` : ""}>
        {open && (
          <div className="col">
            <RunCard run={open} />
            <dl className="kv"><dt>Criada</dt><dd>{fmtDate(open.created_at)}</dd><dt>Iniciada</dt><dd>{fmtDate(open.started_at)}</dd><dt>Terminada</dt><dd>{fmtDate(open.finished_at)}</dd><dt>Tentativas</dt><dd>{open.attempts}</dd><dt>Parâmetros</dt><dd className="mono">{JSON.stringify(open.params)}</dd></dl>
            {open.result && Object.keys(open.result).length > 0 && <><div className="section-title">Resultado</div><div className="textbox mono pre">{JSON.stringify(open.result, null, 2)}</div></>}
            <div className="section-title">Erros ({open.errors?.length ?? 0})</div>
            {open.errors?.length ? <div className="col" style={{ gap: 8 }}>{open.errors.slice(0, 100).map((e, i) => <div key={i} className="notice danger small"><div><b className="truncate" style={{ display: "block", maxWidth: 520 }}>{e.where ?? "geral"}</b>{e.error ?? e.detail}</div></div>)}</div> : <p className="muted">Nenhum erro registrado.</p>}
          </div>)}
      </Drawer>
    </>
  );
}
