import { useEffect, useState } from "react";
import { api, ApiError, qs } from "../api";
import { useAsync, useLocalState } from "../hooks";
import type { Claim, DocDetail, Evidence, EvidenceCandidate, Page, Review, SeriesCandidate } from "../types";
import { Badge, Button, Card, Drawer, Empty, ErrorBox, Field, Modal, Spinner, Tabs, useToast } from "../ui";
import { CLAIM_STATUS_LABEL, claimTone, fmtDate, hostname, RELATION_LABEL, type Tone } from "../utils";

interface VerifyResult { claim: Claim; factors: Record<string, unknown>; suggested_status: string | null; needs_review: boolean; notes: string[] }
const relTone = (r: string): Tone => (r === "apoio" ? "success" : r === "contradicao" ? "danger" : "neutral");

function NewClaim({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [docId, setDocId] = useState("");
  const [text, setText] = useState("");
  const [topic, setTopic] = useState("");
  const [high, setHigh] = useState(false);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await api.post("/api/v1/claims", { document_id: Number(docId), text: text.trim(), topic: topic || null, high_impact: high }); toast("Afirmação registrada.", "success"); onDone(); onClose(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title="Nova afirmação" footer={<><Button onClick={onClose}>Cancelar</Button><Button variant="primary" loading={busy} disabled={!Number(docId) || text.trim().length < 10} onClick={save}>Registrar</Button></>}>
      <div className="col">
        <Field label="Número do documento de origem" hint="Veja o número na aba Documentos (ele aparece ao abrir um documento: ‘Documento #12’). Também dá para criar a afirmação direto no documento."><input type="number" min={1} value={docId} onChange={(e) => setDocId(e.target.value)} autoFocus /></Field>
        <Field label="Afirmação (frase factual)"><textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} placeholder="Ex.: O governo anunciou investimento de R$ 500 milhões em saneamento em 2026." /></Field>
        <Field label="Tema (opcional)"><input type="text" value={topic} onChange={(e) => setTopic(e.target.value)} /></Field>
        <label className="check"><input type="checkbox" checked={high} onChange={(e) => setHigh(e.target.checked)} />Alto impacto institucional (exige revisão humana mesmo se corroborada)</label>
      </div>
    </Modal>
  );
}

function EvidenceAdder({ claim, onAdded }: { claim: Claim; onAdded: () => void }) {
  const toast = useToast();
  const [tab, setTab] = useState<"manual" | "docs" | "series">("docs");
  const err = (e: unknown) => toast(e instanceof ApiError ? e.message : "Erro", "danger");

  // manual
  const [m, setM] = useState({ url: "", excerpt: "", relation: "apoio", is_primary: false, origin: "" });
  const addManual = async () => {
    try { await api.post(`/api/v1/claims/${claim.id}/evidence`, { ...m, origin: m.origin || null }); toast("Evidência registrada.", "success"); setM({ ...m, url: "", excerpt: "" }); onAdded(); } catch (e) { err(e); }
  };
  // documentos
  const [cands, setCands] = useState<EvidenceCandidate[] | null>(null);
  const [loadingC, setLoadingC] = useState(false);
  const findDocs = async () => { setLoadingC(true); try { setCands((await api.get<{ candidates: EvidenceCandidate[] }>(`/api/v1/claims/${claim.id}/evidence-candidates?limit=10`)).candidates); } catch (e) { err(e); } finally { setLoadingC(false); } };
  const register = async (c: EvidenceCandidate, relation: string) => {
    try { await api.post(`/api/v1/claims/${claim.id}/evidence`, { url: c.suggested_evidence.url, excerpt: c.suggested_evidence.excerpt, document_id: c.document_id, relation, origin: c.source_name ?? hostname(c.url) }); toast(`Registrada como ${RELATION_LABEL[relation].toLowerCase()}.`, "success"); onAdded(); } catch (e) { err(e); }
  };
  // séries
  const [sc, setSc] = useState<{ detected: { numbers: number[]; percentages: number[]; periods: string[] }; candidates: SeriesCandidate[] } | null>(null);
  const [sel, setSel] = useState<SeriesCandidate | null>(null);
  const [period, setPeriod] = useState("");
  const [value, setValue] = useState("");
  const [tol, setTol] = useState("0.5");
  const [prim, setPrim] = useState(false);
  const [res, setRes] = useState<{ evidence: Evidence; comparison: Record<string, unknown>; warnings: string[] } | null>(null);
  const findSeries = async () => {
    setLoadingC(true); setRes(null);
    try { const r = await api.get<NonNullable<typeof sc>>(`/api/v1/claims/${claim.id}/series-candidates?limit=8`); setSc(r); setSel(null); setPeriod(r.detected.periods[0] ?? ""); setValue(String((r.detected.numbers[0] ?? r.detected.percentages[0]) ?? "")); } catch (e) { err(e); } finally { setLoadingC(false); }
  };
  const submitSeries = async () => {
    if (!sel) return;
    try { const r = await api.post<NonNullable<typeof res>>(`/api/v1/claims/${claim.id}/evidence/from-series`, { series_code: sel.code, period, claimed_value: value === "" ? null : Number(value.replace(",", ".")), tolerance_pct: Number(tol) || 0.5, is_primary: prim, relation: "auto" }); setRes(r); onAdded(); } catch (e) { err(e); }
  };

  return (
    <div>
      <Tabs tabs={[{ id: "docs", label: "De outros documentos" }, { id: "series", label: "De séries estatísticas" }, { id: "manual", label: "Manual" }]} value={tab} onChange={setTab} />
      {tab === "docs" && (
        <div className="col">
          <p className="muted small">Procura, nos documentos já coletados de <b>outros sites</b>, trechos sobre o mesmo assunto. Leia o trecho e escolha se ele <b>apoia</b>, <b>contradiz</b> ou apenas <b>contextualiza</b> a afirmação: nada é registrado sozinho.</p>
          <div><Button icon="search" loading={loadingC} onClick={findDocs}>Buscar candidatos</Button></div>
          {cands && !cands.length && <p className="muted">Nenhum trecho relevante em outros sites. Cadastre mais fontes ou use a aba Manual.</p>}
          {cands?.map((c, i) => (
            <div className="ev" key={i}>
              <div className="row between wrap"><a className="strong" href={c.url} target="_blank" rel="noreferrer">{c.title || hostname(c.url)}</a><span className="small muted">{c.source_name ?? c.domain} · {fmtDate(c.published_at, false)}</span></div>
              <div className="pre">{c.excerpt}</div>
              <div className="row gap-sm wrap">{c.matched_terms.slice(0, 6).map((t) => <span className="chip plain" key={t}>{t}</span>)}{c.matched_numbers.length > 0 && <Badge tone="info">números coincidem</Badge>}{c.matched_periods.length > 0 && <Badge tone="info">período coincide</Badge>}</div>
              {c.warning && <div className="notice warn small">{c.warning}</div>}
              <div className="row gap-sm wrap"><span className="small muted">Registrar como:</span>{["apoio", "contradicao", "contexto"].map((r) => <Button key={r} size="sm" onClick={() => register(c, r)}>{RELATION_LABEL[r]}</Button>)}</div>
            </div>))}
        </div>)}
      {tab === "series" && (
        <div className="col">
          <p className="muted small">Compara o número da afirmação com o valor de uma série estatística já sincronizada (aba <a href="#/dados">Dados estatísticos</a>). Divergência vira uma evidência de contradição que segue para <b>revisão humana</b>, nunca um veredicto automático.</p>
          <div><Button icon="search" loading={loadingC} onClick={findSeries}>Sugerir séries</Button></div>
          {sc && <div className="small muted">Detectado na afirmação — números: <b>{sc.detected.numbers.join(", ") || "—"}</b> · percentuais: <b>{sc.detected.percentages.join(", ") || "—"}</b> · períodos: <b>{sc.detected.periods.join(", ") || "—"}</b></div>}
          {sc && !sc.candidates.length && <p className="muted">Nenhuma série do catálogo parece tratar desse assunto. Sincronize o catálogo em Dados estatísticos ou busque manualmente lá.</p>}
          {sc?.candidates.map((c) => (
            <label key={c.code} className="ev" style={{ cursor: "pointer", borderColor: sel?.code === c.code ? "var(--primary)" : undefined }}>
              <div className="row gap-sm"><input type="radio" name="serie" checked={sel?.code === c.code} onChange={() => setSel(c)} /><b className="grow">{c.name}</b>{c.has_values ? <Badge tone="success">valores baixados</Badge> : <Badge tone="warn">sem valores</Badge>}</div>
              <div className="small muted">{c.provider_label} · <span className="mono">{c.code}</span> · {c.periodicity ?? "—"} · {c.unit ?? "—"} · fonte original: {c.source_acronym ?? "—"}</div>
            </label>))}
          {sel && (
            <div className="card-body" style={{ background: "var(--surface-2)", borderRadius: 10 }}>
              <div className="form-grid">
                <Field label="Período" hint="AAAA, AAAA-MM ou AAAA-MM-DD"><input type="text" value={period} placeholder="2026-09" onChange={(e) => setPeriod(e.target.value)} /></Field>
                <Field label="Valor citado na afirmação" hint="Deixe vazio para só mostrar o dado."><input type="text" value={value} onChange={(e) => setValue(e.target.value)} /></Field>
                <Field label="Tolerância (%)"><input type="number" step="0.1" min={0} max={50} value={tol} onChange={(e) => setTol(e.target.value)} /></Field>
                <label className="check" style={{ alignSelf: "end", paddingBottom: 8 }}><input type="checkbox" checked={prim} onChange={(e) => setPrim(e.target.checked)} />Fonte primária (o provedor produz o dado)</label>
              </div>
              <div style={{ marginTop: 12 }}><Button variant="primary" disabled={!/^\d{4}(-\d{2}(-\d{2})?)?$/.test(period)} onClick={submitSeries}>Registrar evidência da série</Button></div>
            </div>)}
          {res && (
            <div className="col" style={{ gap: 8 }}>
              <div className={`ev ${res.evidence.relation}`}><div className="row gap-sm"><Badge tone={relTone(res.evidence.relation)}>{RELATION_LABEL[res.evidence.relation]}</Badge><b>Evidência registrada</b></div><div className="pre">{res.evidence.excerpt}</div></div>
              {res.warnings.map((w, i) => <div key={i} className="notice warn small">{w}</div>)}
            </div>)}
        </div>)}
      {tab === "manual" && (
        <div className="col">
          <div className="form-grid">
            <div className="full"><Field label="URL da fonte da evidência"><input type="url" value={m.url} placeholder="https://…" onChange={(e) => setM({ ...m, url: e.target.value })} /></Field></div>
            <div className="full"><Field label="Trecho que sustenta a evidência"><textarea rows={3} value={m.excerpt} onChange={(e) => setM({ ...m, excerpt: e.target.value })} /></Field></div>
            <Field label="Relação com a afirmação"><select value={m.relation} onChange={(e) => setM({ ...m, relation: e.target.value })}><option value="apoio">Apoia</option><option value="contradicao">Contradiz</option><option value="contexto">Contextualiza</option></select></Field>
            <Field label="Origem dos dados (opcional)" hint="Ex.: IBGE. Mesma origem = não independente."><input type="text" value={m.origin} onChange={(e) => setM({ ...m, origin: e.target.value })} /></Field>
            <label className="check full"><input type="checkbox" checked={m.is_primary} onChange={(e) => setM({ ...m, is_primary: e.target.checked })} />É o documento oficial de origem (fonte primária)</label>
          </div>
          <div><Button variant="primary" disabled={!/^https?:\/\//.test(m.url) || m.excerpt.trim().length < 5} onClick={addManual}>Registrar evidência</Button></div>
        </div>)}
    </div>
  );
}

function ClaimDrawer({ id, onClose, onChanged }: { id: number; onClose: () => void; onChanged: () => void }) {
  const toast = useToast();
  const claim = useAsync(() => api.get<Claim>(`/api/v1/claims/${id}`), [id]);
  const ev = useAsync(() => api.get<Evidence[]>(`/api/v1/claims/${id}/evidence`), [id]);
  const doc = useAsync(() => (claim.data ? api.get<DocDetail>(`/api/v1/documents/${claim.data.document_id}`) : Promise.resolve(null)), [claim.data?.document_id]);
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [busy, setBusy] = useState(false);
  const c = claim.data;
  const verify = async () => {
    setBusy(true);
    try { const r = await api.post<VerifyResult>(`/api/v1/claims/${id}/verify`); setResult(r); claim.reload(); onChanged(); if (r.needs_review) toast("Enviada para a fila de revisão humana.", "info"); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  return (
    <Drawer open onClose={onClose} title={`Afirmação #${id}`}>
      {claim.loading && !c ? <Spinner /> : claim.error ? <ErrorBox message={claim.error} onRetry={claim.reload} /> : c && (
        <div className="col">
          <blockquote style={{ margin: 0, padding: "10px 14px", borderLeft: "4px solid var(--primary)", background: "var(--surface-2)", borderRadius: 8, fontSize: 15.5 }}>{c.text}</blockquote>
          <div className="small muted">{c.attributed_to && <>Atribuída a <b>{c.attributed_to}</b> · </>}{c.high_impact && <Badge tone="warn">alto impacto</Badge>} {doc.data && <>Documento: <a href={doc.data.url} target="_blank" rel="noreferrer">{doc.data.title || hostname(doc.data.url)}</a></>}</div>
          <div className="row wrap"><Badge tone={claimTone(c.status)}>{CLAIM_STATUS_LABEL[c.status] ?? c.status}</Badge><Button variant="primary" icon="shield" loading={busy} onClick={verify}>Verificar agora</Button><span className="small muted">Analisada: {fmtDate(c.analyzed_at)}</span></div>
          {c.status_explanation && <div className="notice"><span>{c.status_explanation}</span></div>}
          {c.evidence_strength != null && <div><div className="row between small"><span>Força das evidências (indicador operacional)</span><b>{Math.round(c.evidence_strength * 100)}%</b></div><div className="meter"><i style={{ width: `${c.evidence_strength * 100}%` }} /></div><div className="hint">Não é a probabilidade de a afirmação ser verdadeira.</div></div>}
          {result && <div className="col" style={{ gap: 6 }}>{result.suggested_status && <div className="notice warn small">Sugestão do sistema (sujeita a revisão humana): <b>{CLAIM_STATUS_LABEL[result.suggested_status] ?? result.suggested_status}</b></div>}{result.notes.map((n, i) => <div key={i} className="notice warn small">{n}</div>)}<details><summary className="small muted" style={{ cursor: "pointer" }}>Fatores da análise</summary><div className="textbox mono pre" style={{ marginTop: 6 }}>{JSON.stringify(result.factors, null, 2)}</div></details></div>}
          <div className="section-title">Evidências ({ev.data?.length ?? 0})</div>
          {ev.data?.length ? ev.data.map((e) => (
            <div className={`ev ${e.relation}`} key={e.id}>
              <div className="row between wrap"><span className="row gap-sm"><Badge tone={relTone(e.relation)}>{RELATION_LABEL[e.relation]}</Badge>{e.is_primary && <Badge tone="info">fonte primária</Badge>}{e.origin && <Badge>origem: {e.origin}</Badge>}</span><span className="small muted">{fmtDate(e.registered_at)}</span></div>
              <div className="pre">{e.excerpt}</div><a className="small truncate" href={e.url} target="_blank" rel="noreferrer">{e.url}</a>
            </div>)) : <p className="muted small">Ainda sem evidências. Sem evidências o resultado é “inconclusiva”, nunca “falso”.</p>}
          <div className="section-title">Adicionar evidência</div>
          <EvidenceAdder claim={c} onAdded={() => { ev.reload(); }} />
        </div>)}
    </Drawer>
  );
}

function Claims() {
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [open, setOpen] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const LIMIT = 20;
  useEffect(() => setOffset(0), [status]);
  const list = useAsync(() => api.get<Page<Claim>>(`/api/v1/claims${qs({ status, limit: LIMIT, offset })}`), [status, offset]);
  return (
    <>
      <div className="toolbar">
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrar por situação" style={{ width: 230 }}><option value="">Todas as situações</option>{Object.entries(CLAIM_STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
        <Button variant="primary" icon="plus" className="right" onClick={() => setAdding(true)}>Nova afirmação</Button>
      </div>
      <Card pad={false}>
        {list.loading && !list.data ? <Spinner /> : list.error ? <div className="card-body"><ErrorBox message={list.error} onRetry={list.reload} /></div> : !list.data?.items.length ? <Empty icon="shield" title="Nenhuma afirmação">Abra um documento em <a href="#/documentos">Documentos</a> e use “Extrair afirmações”, ou clique em Nova afirmação.</Empty> : (
          <>
            <div className="table-wrap"><table>
              <thead><tr><th>Afirmação</th><th>Situação</th><th>Força</th><th>Doc.</th><th>Analisada</th></tr></thead>
              <tbody>{list.data.items.map((c) => (
                <tr key={c.id} className="click" onClick={() => setOpen(c.id)}>
                  <td><div className="cell-title" style={{ fontWeight: 500, maxWidth: 560 }}>{c.text}</div>{c.high_impact && <Badge tone="warn">alto impacto</Badge>}</td>
                  <td><Badge tone={claimTone(c.status)}>{CLAIM_STATUS_LABEL[c.status] ?? c.status}</Badge></td>
                  <td>{c.evidence_strength != null ? `${Math.round(c.evidence_strength * 100)}%` : "—"}</td><td className="muted">#{c.document_id}</td><td className="small">{fmtDate(c.analyzed_at)}</td>
                </tr>))}</tbody>
            </table></div>
            <div className="pager"><span>{offset + 1}–{Math.min(offset + LIMIT, list.data.total)} de {list.data.total}</span><Button size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - LIMIT))}>Anterior</Button><Button size="sm" disabled={offset + LIMIT >= list.data.total} onClick={() => setOffset(offset + LIMIT)}>Próxima</Button></div>
          </>)}
      </Card>
      {open != null && <ClaimDrawer id={open} onClose={() => setOpen(null)} onChanged={list.reload} />}
      {adding && <NewClaim onClose={() => setAdding(false)} onDone={list.reload} />}
    </>
  );
}

const DECISIONS = ["corroborada", "contradita", "parcialmente_corroborada", "fora_de_contexto", "desatualizada", "inconclusiva"];

function ReviewCard({ r, onDone }: { r: Review; onDone: () => void }) {
  const toast = useToast();
  const claim = useAsync(() => api.get<Claim>(`/api/v1/claims/${r.claim_id}`), [r.claim_id]);
  const ev = useAsync(() => api.get<Evidence[]>(`/api/v1/claims/${r.claim_id}/evidence`), [r.claim_id]);
  const [reviewer, setReviewer] = useLocalState("ip_reviewer", "");
  const [decision, setDecision] = useState("inconclusiva");
  const [just, setJust] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try { await api.post(`/api/v1/reviews/${r.id}/decision`, { reviewer, decision, justification: just }); toast("Decisão registrada.", "success"); onDone(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  const pending = r.status === "pendente";
  return (
    <Card title={<span className="row gap-sm"><Badge tone={r.priority <= 1 ? "danger" : "info"}>prioridade {r.priority}</Badge>{r.reason}</span>}>
      <div className="col">
        {claim.data && <blockquote style={{ margin: 0, padding: "8px 12px", borderLeft: "4px solid var(--primary)", background: "var(--surface-2)", borderRadius: 8 }}>{claim.data.text}{claim.data.status_explanation && <div className="small muted" style={{ marginTop: 6 }}>{claim.data.status_explanation}</div>}</blockquote>}
        {ev.data?.map((e) => <div className={`ev ${e.relation}`} key={e.id}><div className="row gap-sm"><Badge tone={relTone(e.relation)}>{RELATION_LABEL[e.relation]}</Badge>{e.is_primary && <Badge tone="info">primária</Badge>}{e.origin && <Badge>origem: {e.origin}</Badge>}</div><div className="pre small">{e.excerpt}</div><a className="small truncate" href={e.url} target="_blank" rel="noreferrer">{e.url}</a></div>)}
        {pending ? (
          <>
            <div className="form-grid"><Field label="Revisor(a)"><input type="text" value={reviewer} onChange={(e) => setReviewer(e.target.value)} placeholder="Seu nome" /></Field><Field label="Decisão"><select value={decision} onChange={(e) => setDecision(e.target.value)}>{DECISIONS.map((d) => <option key={d} value={d}>{CLAIM_STATUS_LABEL[d]}</option>)}</select></Field></div>
            <Field label="Justificativa" hint="Mínimo de 10 caracteres. Fica registrada no histórico."><textarea rows={3} value={just} onChange={(e) => setJust(e.target.value)} /></Field>
            <div><Button variant="primary" loading={busy} disabled={reviewer.trim().length < 2 || just.trim().length < 10} onClick={submit}>Registrar decisão</Button></div>
          </>
        ) : <div className="notice"><span><b>{CLAIM_STATUS_LABEL[r.decision ?? ""] ?? r.decision}</b> por {r.reviewer} em {fmtDate(r.decided_at)}. {r.justification}</span></div>}
      </div>
    </Card>
  );
}

function Reviews() {
  const [st, setSt] = useState<"pendente" | "decidida">("pendente");
  const list = useAsync(() => api.get<Page<Review>>(`/api/v1/reviews${qs({ status: st, limit: 50 })}`), [st]);
  return (
    <>
      <div className="toolbar"><select value={st} onChange={(e) => setSt(e.target.value as "pendente" | "decidida")} aria-label="Situação" style={{ width: 200 }}><option value="pendente">Pendentes</option><option value="decidida">Já decididas (histórico)</option></select></div>
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !list.data?.items.length ? <Card><Empty icon="shield" title={st === "pendente" ? "Nenhuma revisão pendente" : "Nenhuma decisão registrada"}>Casos de contradição, divergência de valores ou alto impacto aparecem aqui para decisão humana.</Empty></Card> : <div className="col" style={{ gap: 16 }}>{list.data.items.map((r) => <ReviewCard key={r.id} r={r} onDone={list.reload} />)}</div>}
    </>
  );
}

export default function Verification() {
  const [tab, setTab] = useState<"claims" | "reviews">("claims");
  const pending = useAsync(() => api.get<Page<Review>>("/api/v1/reviews?status=pendente&limit=1"), [tab]);
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Verificação de afirmações</h1><p>Compare afirmações com evidências de outros sites e de séries estatísticas. “Não encontrado” nunca vira “falso”; casos delicados vão para revisão humana.</p></div></div>
      <Tabs tabs={[{ id: "claims", label: "Afirmações" }, { id: "reviews", label: "Fila de revisão", badge: pending.data?.total }]} value={tab} onChange={setTab} />
      {tab === "claims" ? <Claims /> : <Reviews />}
    </>
  );
}
