import { useEffect, useMemo, useState } from "react";
import { api, ApiError, qs } from "../api";
import { useAsync, useDebounced, useHashQuery } from "../hooks";
import { useRuns } from "../runs";
import type { Claim, Doc, DocDetail, Page, Source, Version } from "../types";
import { Badge, Button, Card, Drawer, Empty, ErrorBox, Field, Icon, Modal, Spinner, useToast } from "../ui";
import { CLAIM_STATUS_LABEL, claimTone, downloadCsv, fmtDate, fmtNum, hostname } from "../utils";

function DocDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const toast = useToast();
  const doc = useAsync(() => api.get<DocDetail>(`/api/v1/documents/${id}`), [id]);
  const claims = useAsync(() => api.get<Page<Claim>>(`/api/v1/claims${qs({ document_id: id, limit: 100 })}`), [id]);
  const [full, setFull] = useState(false);
  const [version, setVersion] = useState<Version | null>(null);
  const [busy, setBusy] = useState(false);
  const [newClaim, setNewClaim] = useState("");
  const d = doc.data;

  const extract = async () => {
    setBusy(true);
    try { const r = await api.post<Claim[]>(`/api/v1/documents/${id}/extract-claims`); toast(r.length ? `${r.length} afirmação(ões) candidata(s) encontrada(s).` : "Nenhuma frase com números, datas ou verbos factuais foi encontrada.", r.length ? "success" : "info"); claims.reload(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  const addClaim = async () => {
    try { await api.post("/api/v1/claims", { document_id: id, text: newClaim.trim() }); setNewClaim(""); toast("Afirmação registrada.", "success"); claims.reload(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); }
  };
  const openVersion = async (v: Version) => { try { setVersion(await api.get<Version>(`/api/v1/documents/${id}/versions/${v.id}`)); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } };

  return (
    <Drawer open onClose={onClose} title={d?.title || `Documento #${id}`}>
      {doc.loading && !d ? <Spinner /> : doc.error ? <ErrorBox message={doc.error} onRetry={doc.reload} /> : d && (
        <div className="col">
          <div className="row wrap"><a className="strong" href={d.url} target="_blank" rel="noreferrer"><Icon name="ext" size={15} /> Abrir original ({hostname(d.url)})</a>
            {d.duplicate_of_id && <Badge tone="warn">cópia do documento #{d.duplicate_of_id}</Badge>}<Badge tone={d.extraction_state === "ok" ? "success" : "warn"}>extração: {d.extraction_state}</Badge></div>
          <dl className="kv"><dt>Publicado</dt><dd>{fmtDate(d.published_at)}</dd><dt>Coletado</dt><dd>{fmtDate(d.collected_at)}</dd><dt>Autor</dt><dd>{d.author ?? "não informado"}</dd><dt>Hash</dt><dd className="mono">{d.content_hash?.slice(0, 16) ?? "—"}…</dd><dt>Situação</dt><dd>{d.processing_status}</dd></dl>
          <div className="section-title">Texto extraído</div>
          {d.text ? <><div className="textbox pre">{full ? d.text : d.text.slice(0, 4000)}{!full && d.text.length > 4000 && "…"}</div>{d.text.length > 4000 && <Button size="sm" onClick={() => setFull(!full)}>{full ? "Mostrar menos" : `Mostrar tudo (${fmtNum(d.text.length)} caracteres)`}</Button>}</> : <p className="muted">Sem texto extraído.</p>}
          <div className="section-title">Versões ({d.versions.length})</div>
          <div className="list">{d.versions.map((v, i) => <div className="list-item row between" key={v.id}><span>{i === d.versions.length - 1 ? <Badge tone="info">atual</Badge> : null} {fmtDate(v.captured_at)} <span className="mono muted">{v.content_hash.slice(0, 10)}</span></span><Button size="sm" variant="ghost" icon="eye" onClick={() => openVersion(v)}>Ver texto</Button></div>)}</div>
          <div className="section-title">Afirmações deste documento</div>
          <div className="row gap-sm wrap"><Button icon="sparkles" loading={busy} onClick={extract}>Extrair afirmações automaticamente</Button></div>
          {claims.data?.items.length ? <div className="list">{claims.data.items.map((c) => <div className="list-item" key={c.id}><div className="row between" style={{ alignItems: "flex-start" }}><span>{c.text}</span><Badge tone={claimTone(c.status)}>{CLAIM_STATUS_LABEL[c.status] ?? c.status}</Badge></div></div>)}</div> : <p className="muted small">Nenhuma afirmação registrada. A extração automática é uma heurística: confira o resultado.</p>}
          <Field label="Registrar afirmação manualmente"><textarea value={newClaim} rows={2} placeholder="Cole uma frase factual do texto (ex.: ‘A obra foi concluída em março de 2026’)" onChange={(e) => setNewClaim(e.target.value)} /></Field>
          <div><Button variant="primary" disabled={newClaim.trim().length < 10} onClick={addClaim}>Registrar afirmação</Button> <a className="small" href="#/verificacao" style={{ marginLeft: 8 }}>Ir para a verificação</a></div>
        </div>)}
      <Modal open={!!version} onClose={() => setVersion(null)} title={`Versão de ${fmtDate(version?.captured_at)}`} wide><div className="textbox pre" style={{ maxHeight: "60vh" }}>{version?.text ?? "Sem texto."}</div></Modal>
    </Drawer>
  );
}

export default function Documents() {
  const { version } = useRuns();
  const hq = useHashQuery();
  const [q, setQ] = useState("");
  const dq = useDebounced(q);
  const [sourceId, setSourceId] = useState("");
  const [state, setState] = useState("");
  const [hideDup, setHideDup] = useState(true);
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const LIMIT = 20;
  useEffect(() => { const o = hq.get("open"); if (o) setOpen(Number(o)); }, [hq]);
  const sources = useAsync(() => api.get<Page<Source>>("/api/v1/sources?limit=200"), [version]);
  const names = useMemo(() => new Map((sources.data?.items ?? []).map((s) => [s.id, s.name])), [sources.data]);
  useEffect(() => setOffset(0), [dq, sourceId, state, hideDup]);
  const list = useAsync(() => api.get<Page<Doc>>(`/api/v1/documents${qs({ q: dq, source_id: sourceId, extraction_state: state, hide_duplicates: hideDup || undefined, limit: LIMIT, offset })}`), [dq, sourceId, state, hideDup, offset, version]);
  const close = () => { setOpen(null); if (window.location.hash.includes("open=")) window.location.hash = "/documentos"; };
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Documentos coletados</h1><p>Tudo que foi extraído das fontes. Pesquise no título e no texto; cada documento guarda o histórico de versões.</p></div>
        <Button icon="download" disabled={!list.data?.items.length} onClick={() => downloadCsv("documentos.csv", (list.data?.items ?? []).map((d) => ({ id: d.id, titulo: d.title, url: d.url, fonte: names.get(d.source_id ?? -1) ?? "", publicado: d.published_at, coletado: d.collected_at, extracao: d.extraction_state })))}>Exportar página (CSV)</Button></div>
      <div className="toolbar">
        <input className="search" type="search" placeholder="Pesquisar no título e no texto…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Pesquisar documentos" />
        <select value={sourceId} onChange={(e) => setSourceId(e.target.value)} aria-label="Filtrar por fonte" style={{ width: 210 }}><option value="">Todas as fontes</option>{sources.data?.items.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
        <select value={state} onChange={(e) => setState(e.target.value)} aria-label="Filtrar por extração" style={{ width: 190 }}><option value="">Qualquer extração</option><option value="ok">Extração ok</option><option value="vazio">Sem texto extraído</option></select>
        <label className="check small"><input type="checkbox" checked={hideDup} onChange={(e) => setHideDup(e.target.checked)} />Ocultar cópias</label>
      </div>
      <Card pad={false}>
        {list.loading && !list.data ? <Spinner /> : list.error ? <div className="card-body"><ErrorBox message={list.error} onRetry={list.reload} /></div> : !list.data?.items.length ? <Empty icon="file" title="Nenhum documento encontrado">{list.data?.total === 0 && !dq && !sourceId ? <>Cadastre e colete uma fonte em <a href="#/fontes">Fontes</a>.</> : "Tente outros termos ou limpe os filtros."}</Empty> : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>Documento</th><th>Fonte</th><th>Publicado</th><th>Coletado</th><th>Extração</th></tr></thead>
              <tbody>{list.data.items.map((d) => (
                <tr key={d.id} className="click" onClick={() => setOpen(d.id)}>
                  <td><div className="cell-title truncate">{d.title || "(sem título)"}</div><div className="cell-sub truncate">{hostname(d.url)}</div></td>
                  <td className="small">{names.get(d.source_id ?? -1) ?? "—"}</td><td className="small">{fmtDate(d.published_at, false)}</td><td className="small">{fmtDate(d.collected_at)}</td>
                  <td><Badge tone={d.extraction_state === "ok" ? "success" : "warn"}>{d.extraction_state}</Badge>{d.duplicate_of_id && <> <Badge tone="warn">cópia</Badge></>}</td>
                </tr>))}</tbody>
            </table></div>
            <div className="pager"><span>{offset + 1}–{Math.min(offset + LIMIT, list.data.total)} de {fmtNum(list.data.total)}</span><Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Anterior</Button><Button size="sm" disabled={offset + LIMIT >= list.data.total} onClick={() => setOffset(offset + LIMIT)}>Próxima</Button></div>
          </>)}
      </Card>
      {open != null && <DocDrawer id={open} onClose={close} />}
    </>
  );
}
