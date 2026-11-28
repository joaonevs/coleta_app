import { useEffect, useMemo, useState } from "react";
import { api, ApiError, qs } from "../api";
import { LineChart } from "../charts";
import { useAsync, useDebounced } from "../hooks";
import { useRuns } from "../runs";
import type { Page, Series, SeriesValue, Theme } from "../types";
import { Badge, Button, Card, Drawer, Empty, ErrorBox, Spinner, useToast } from "../ui";
import { downloadCsv, fmtDate, fmtNum, fmtVal } from "../utils";

function SeriesDrawer({ code, onClose, onChanged }: { code: string; onClose: () => void; onChanged: () => void }) {
  const { track, version } = useRuns();
  const toast = useToast();
  const s = useAsync(() => api.get<Series>(`/api/v1/series/${encodeURIComponent(code)}`), [code, version]);
  const [range, setRange] = useState(120);
  const vals = useAsync(() => api.get<Page<SeriesValue>>(`/api/v1/series/${encodeURIComponent(code)}/values${qs({ order: "desc", limit: 1000 })}`), [code, version]);
  const [busy, setBusy] = useState(false);
  const d = s.data;
  const points = useMemo(() => (vals.data?.items ?? []).slice().reverse().slice(-range).map((v) => ({ date: v.ref_date, value: v.value })), [vals.data, range]);
  const sync = async () => {
    setBusy(true);
    try { await api.post("/api/v1/ipeadata/sync", { scope: "valores", series_codes: [code], only_stale: false }); toast("Sincronização de valores iniciada.", "success"); track(); onChanged(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  return (
    <Drawer open onClose={onClose} title={d?.name || code}>
      {s.loading && !d ? <Spinner /> : s.error ? <ErrorBox message={s.error} onRetry={s.reload} /> : d && (
        <div className="col">
          <div className="row wrap gap-sm"><Badge>{d.provider}</Badge><span className="mono muted">{d.code}</span>{d.status && <Badge tone={d.status === "A" ? "success" : "warn"}>{d.status === "A" ? "ativa" : "inativa"}</Badge>}</div>
          <dl className="kv"><dt>Periodicidade</dt><dd>{d.periodicity ?? "—"}</dd><dt>Unidade</dt><dd>{d.unit ?? "—"}{d.multiplier && d.multiplier !== "-" ? ` (multiplicador: ${d.multiplier})` : ""}</dd><dt>Fonte original</dt><dd>{d.source_acronym ?? "—"}{d.source_name ? ` — ${d.source_name}` : ""}</dd><dt>Base</dt><dd>{d.base_name ?? "—"}</dd><dt>Atualizada no provedor</dt><dd>{fmtDate(d.provider_updated_at)}</dd><dt>Valores baixados</dt><dd>{d.values_count ? `${fmtNum(d.values_count)} pontos (em ${fmtDate(d.values_synced_at)})` : "ainda não"}</dd></dl>
          {d.comment && <><div className="section-title">Descrição</div><div className="textbox pre">{d.comment}</div></>}
          <div className="row wrap"><Button variant="primary" icon="download" loading={busy} onClick={sync} disabled={d.provider !== "ipeadata"}>{d.values_count ? "Atualizar valores" : "Baixar valores"}</Button>{d.api_url && <a className="small" href={d.api_url} target="_blank" rel="noreferrer">Abrir dados na API de origem <span aria-hidden>↗</span></a>}</div>
          {d.provider !== "ipeadata" && <p className="hint">A sincronização de valores desta série depende do conector do provedor.</p>}
          {d.values_count > 0 && (
            <>
              <div className="row between wrap"><div className="section-title" style={{ margin: 0 }}>Evolução</div><span className="row gap-sm">{[60, 120, 400, 1000].map((n) => <Button key={n} size="sm" variant={range === n ? "primary" : "subtle"} onClick={() => setRange(n)}>{n === 1000 ? "tudo" : `últimos ${n}`}</Button>)}</span></div>
              {vals.loading && !vals.data ? <Spinner /> : <LineChart points={points} />}
              <div className="row between"><div className="section-title" style={{ margin: 0 }}>Últimos valores</div><Button size="sm" icon="download" onClick={() => downloadCsv(`${d.code}.csv`, (vals.data?.items ?? []).slice().reverse().map((v) => ({ data: v.ref_date, valor: v.value, nivel: v.territory_level, territorio: v.territory_code })))}>Exportar CSV</Button></div>
              <div className="table-wrap" style={{ maxHeight: 260, overflow: "auto" }}><table><thead><tr><th>Data</th><th>Valor</th></tr></thead><tbody>{(vals.data?.items ?? []).slice(0, 20).map((v, i) => <tr key={i}><td>{v.ref_date}</td><td>{fmtVal(v.value)}</td></tr>)}</tbody></table></div>
            </>)}
        </div>)}
    </Drawer>
  );
}

export default function DataPage() {
  const { version, track } = useRuns();
  const toast = useToast();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const [theme, setTheme] = useState<number | null>(null);
  const [hasValues, setHasValues] = useState("");
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const LIMIT = 20;
  const themes = useAsync(() => api.get<Theme[]>("/api/v1/ipeadata/themes"), [version]);
  useEffect(() => setOffset(0), [dq, theme, hasValues]);
  const list = useAsync(() => api.get<Page<Series>>(`/api/v1/series${qs({ q: dq, theme_code: theme, has_values: hasValues === "" ? undefined : hasValues === "1", limit: LIMIT, offset })}`), [dq, theme, hasValues, offset, version]);

  const tree = useMemo(() => {
    const all = themes.data ?? [];
    const known = new Set(all.map((t) => t.code));
    const roots = all.filter((t) => t.parent_code == null);
    const orphan = new Map<number, Theme[]>();
    all.filter((t) => t.parent_code != null && !known.has(t.parent_code)).forEach((t) => orphan.set(t.parent_code!, [...(orphan.get(t.parent_code!) ?? []), t]));
    const kids = (c: number) => all.filter((t) => t.parent_code === c);
    return { roots, orphan, kids };
  }, [themes.data]);

  const syncCatalog = async () => {
    setSyncing(true);
    try { await api.post("/api/v1/ipeadata/sync", { scope: "catalogo" }); toast("Sincronização do catálogo iniciada. Pode levar alguns minutos; acompanhe no canto da tela.", "success"); track(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setSyncing(false); }
  };
  const total = (t: Theme): number => t.series_count + tree.kids(t.code).reduce((n, k) => n + total(k), 0); // soma dos subtemas
  const Item = ({ t, child }: { t: Theme; child?: boolean }) => (
    <div className={child ? "tree-child" : undefined}>
      <div className={`tree-item ${theme === t.code ? "active" : ""}`} role="button" tabIndex={0} onClick={() => setTheme(theme === t.code ? null : t.code)} onKeyDown={(e) => { if (e.key === "Enter") setTheme(theme === t.code ? null : t.code); }}>{t.name}<span className="n" title="Séries neste tema e nos subtemas">{total(t)}</span></div>
      {tree.kids(t.code).map((k) => <Item key={k.code} t={k} child />)}
    </div>
  );
  const count = list.data?.total ?? 0;
  const empty = !themes.loading && !(themes.data?.length) && !count;
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Dados estatísticos</h1><p>Séries oficiais (hoje: Ipeadata, via API). Elas servem de evidência numérica na Verificação. Os valores são dados do provedor, não verificações do sistema.</p></div>
        <Button variant="primary" icon="refresh" loading={syncing} onClick={syncCatalog}>Sincronizar catálogo do Ipeadata</Button></div>
      {empty ? <Card><Empty icon="chart" title="O catálogo ainda está vazio">Clique em <b>Sincronizar catálogo do Ipeadata</b>. A primeira vez leva alguns minutos (milhares de séries) e mostra o progresso em tempo real.</Empty></Card> : (
        <div className="grid" style={{ gridTemplateColumns: "260px minmax(0,1fr)", alignItems: "start" }}>
          <Card title="Temas" pad={false}>
            <div style={{ padding: 8, maxHeight: "62vh", overflow: "auto" }}>
              <div className={`tree-item ${theme === null ? "active" : ""}`} role="button" tabIndex={0} onClick={() => setTheme(null)}>Todos os temas</div>
              {themes.loading && !themes.data ? <Spinner /> : tree.roots.map((t) => <Item key={t.code} t={t} />)}
              {[...tree.orphan.entries()].map(([pc, ts]) => (
                <div key={pc}><div className="small muted" style={{ padding: "10px 8px 2px" }} title="O provedor referencia este tema pai, mas não informa o nome dele">Tema pai #{pc} (nome não informado)</div>{ts.map((t) => <Item key={t.code} t={t} child />)}</div>))}
            </div>
          </Card>
          <div>
            <div className="toolbar">
              <input className="search" type="search" placeholder="Buscar série por nome, código ou descrição…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar séries" />
              <select value={hasValues} onChange={(e) => setHasValues(e.target.value)} aria-label="Valores" style={{ width: 200 }}><option value="">Com ou sem valores</option><option value="1">Só com valores baixados</option><option value="0">Sem valores baixados</option></select>
              <span className="muted small right">{fmtNum(count)} série(s)</span>
            </div>
            <Card pad={false}>
              {list.loading && !list.data ? <Spinner /> : list.error ? <div className="card-body"><ErrorBox message={list.error} onRetry={list.reload} /></div> : !list.data?.items.length ? <Empty icon="search" title="Nenhuma série encontrada" /> : (
                <>
                  <div className="table-wrap"><table>
                    <thead><tr><th>Série</th><th>Periodicidade</th><th>Unidade</th><th>Fonte</th><th>Valores</th></tr></thead>
                    <tbody>{list.data.items.map((s) => (
                      <tr key={s.code} className="click" onClick={() => setOpen(s.code)}>
                        <td><div className="cell-title truncate" style={{ fontWeight: 600 }}>{s.name}</div><div className="cell-sub mono">{s.code}</div></td>
                        <td className="small">{s.periodicity ?? "—"}</td><td className="small">{s.unit ?? "—"}</td><td className="small">{s.source_acronym ?? "—"}</td>
                        <td>{s.values_count ? <Badge tone="success">{fmtNum(s.values_count)} pontos</Badge> : <span className="muted small">não baixados</span>}</td>
                      </tr>))}</tbody>
                  </table></div>
                  <div className="pager"><span>{offset + 1}–{Math.min(offset + LIMIT, count)} de {fmtNum(count)}</span><Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Anterior</Button><Button size="sm" disabled={offset + LIMIT >= count} onClick={() => setOffset(offset + LIMIT)}>Próxima</Button></div>
                </>)}
            </Card>
          </div>
        </div>)}
      {open && <SeriesDrawer code={open} onClose={() => setOpen(null)} onChanged={list.reload} />}
    </>
  );
}
