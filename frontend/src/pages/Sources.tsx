import { useMemo, useState } from "react";
import { api, ApiError, qs } from "../api";
import { useAsync } from "../hooks";
import { useRuns } from "../runs";
import type { CrawlConfig, Page, Source } from "../types";
import { Badge, Button, Card, ChipInput, Empty, ErrorBox, Field, Icon, Modal, Spinner, Toggle, useConfirm, useToast } from "../ui";
import { fmtRel, hostname, isHttpUrl, SPHERE_LABEL, VALIDATION_LABEL, type Tone } from "../utils";

const INTERVALS = [[15, "A cada 15 minutos"], [60, "A cada hora"], [180, "A cada 3 horas"], [360, "A cada 6 horas (padrão)"], [720, "A cada 12 horas"], [1440, "Todo dia"], [2880, "A cada 2 dias"], [10080, "Toda semana"]] as const;
const intervalLabel = (m: number) => INTERVALS.find((i) => i[0] === m)?.[1].replace(" (padrão)", "") ?? `${m} min`;
const vTone = (s: string): Tone => (s === "validada" ? "success" : s === "invalida" ? "danger" : s === "candidata" ? "warn" : "neutral");
const DEFAULT_CRAWL: CrawlConfig = { max_depth: 1, max_pages: 20, path_prefix: null, allowed_domains: [], scan_scripts: false };

function CrawlFields({ crawl, onChange }: { crawl: CrawlConfig | null; onChange: (c: CrawlConfig | null) => void }) {
  return (
    <div className="col" style={{ gap: 10 }}>
      <div className="row between">
        <div><div className="field-label">Seguir links do site (rastreamento)</div><div className="hint">Abre também as páginas ligadas à página informada, só dentro do mesmo site.</div></div>
        <Toggle checked={!!crawl} onChange={(v) => onChange(v ? { ...DEFAULT_CRAWL } : null)} label="Seguir links" />
      </div>
      {crawl && (
        <div className="form-grid">
          <Field label="Profundidade" hint="0 = só a página; 1 = + links dela; 2 = + links dos links."><input type="number" min={0} max={5} value={crawl.max_depth} onChange={(e) => onChange({ ...crawl, max_depth: Math.max(0, Math.min(5, Number(e.target.value) || 0)) })} /></Field>
          <Field label="Máximo de páginas" hint="Até 500 (o servidor pode limitar a menos)."><input type="number" min={1} max={500} value={crawl.max_pages} onChange={(e) => onChange({ ...crawl, max_pages: Math.max(1, Math.min(500, Number(e.target.value) || 1)) })} /></Field>
          <Field label="Só caminhos que começam com (opcional)" hint="Ex.: /noticias"><input type="text" value={crawl.path_prefix ?? ""} placeholder="/noticias" onChange={(e) => onChange({ ...crawl, path_prefix: e.target.value || null })} /></Field>
          <Field label="Domínios extras permitidos (opcional)" hint="Inclui subdomínios. Ex.: ipea.gov.br"><ChipInput value={crawl.allowed_domains} onChange={(v) => onChange({ ...crawl, allowed_domains: v })} placeholder="dominio.gov.br" /></Field>
          <div className="full row between"><div><div className="field-label">Procurar links dentro de scripts</div><div className="hint">Para menus montados em JavaScript. Heurístico; nada é executado.</div></div><Toggle checked={crawl.scan_scripts} onChange={(v) => onChange({ ...crawl, scan_scripts: v })} label="Procurar em scripts" /></div>
        </div>
      )}
    </div>
  );
}

function NewSource({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const { track } = useRuns();
  const [multi, setMulti] = useState(false);
  const [url, setUrl] = useState("");
  const [bulk, setBulk] = useState("");
  const [name, setName] = useState("");
  const [type, setType] = useState("auto");
  const [sphere, setSphere] = useState("outra");
  const [interval, setIntervalMin] = useState(360);
  const [crawl, setCrawl] = useState<CrawlConfig | null>(null);
  const [collectNow, setCollectNow] = useState(true);
  const [busy, setBusy] = useState(false);
  const [results, setResults] = useState<{ url: string; ok: boolean; msg: string }[]>([]);

  const urls = useMemo(() => (multi ? bulk.split(/\s+/) : [url]).map((u) => u.trim()).filter(Boolean), [multi, bulk, url]);
  const invalid = urls.filter((u) => !isHttpUrl(u));
  const reset = () => { setUrl(""); setBulk(""); setName(""); setResults([]); };

  const createOne = async (u: string): Promise<{ ok: boolean; msg: string; id?: number }> => {
    try {
      const auto = type === "auto";
      const body: Record<string, unknown> = { name: (!multi && name.trim()) || hostname(u), url: u, source_type: auto ? "html" : type, sphere, collect_interval_minutes: interval };
      if (crawl && type !== "rss") body.crawl = crawl;
      const s = await api.post<Source>("/api/v1/sources", body);
      let note = "cadastrada";
      const v = await api.post<Source>(`/api/v1/sources/${s.id}/validate`);
      if (v.validation_status === "invalida") return { ok: true, msg: `cadastrada, mas a validação falhou: ${v.validation_note ?? ""}`, id: undefined };
      note += ` · ${v.source_type === "rss" ? "feed RSS/Atom detectado" : "página HTML"}`;
      return { ok: true, msg: note, id: s.id };
    } catch (e) { return { ok: false, msg: e instanceof ApiError ? (e.status === 409 ? "já estava cadastrada" : e.message) : "erro inesperado" }; }
  };

  const submit = async () => {
    setBusy(true);
    const out: { url: string; ok: boolean; msg: string }[] = [];
    const ids: number[] = [];
    for (const u of urls) {
      const r = await createOne(u);
      out.push({ url: u, ok: r.ok, msg: r.msg });
      if (r.id) ids.push(r.id);
      setResults([...out]);
    }
    if (collectNow && ids.length) {
      try { await api.post("/api/v1/collection/run", { source_ids: ids }); toast("Coleta iniciada. Veja o progresso no canto da tela.", "success"); track(); }
      catch (e) { toast(e instanceof ApiError ? e.message : "Não foi possível iniciar a coleta", "danger"); }
    }
    setBusy(false);
    onDone();
    if (out.every((o) => o.ok) ) { toast(`${out.length} fonte(s) cadastrada(s).`, "success"); reset(); onClose(); }
  };

  return (
    <Modal open={open} onClose={onClose} title="Cadastrar nova fonte" wide
      footer={<><Button onClick={onClose}>Fechar</Button><Button variant="primary" icon="plus" loading={busy} disabled={!urls.length || invalid.length > 0} onClick={submit}>{multi ? `Cadastrar ${urls.length} URL(s)` : "Cadastrar"}{collectNow ? " e coletar" : ""}</Button></>}>
      <div className="col" style={{ gap: 16 }}>
        <div className="row between"><div className="field-label">Cadastrar várias URLs de uma vez</div><Toggle checked={multi} onChange={setMulti} label="Várias URLs" /></div>
        {multi ? (
          <Field label="URLs (uma por linha)" error={invalid.length ? `${invalid.length} linha(s) não parece(m) uma URL http(s): ${invalid.slice(0, 2).join(", ")}` : undefined}>
            <textarea rows={6} value={bulk} placeholder={"https://exemplo.gov.br/noticias\nhttps://outro-site.gov.br/feed.xml"} onChange={(e) => setBulk(e.target.value)} />
          </Field>
        ) : (
          <div className="form-grid">
            <div className="full"><Field label="Endereço (URL)" error={url && !isHttpUrl(url) ? "Informe uma URL completa, começando com http:// ou https://" : undefined} hint="Um site, uma página de notícias ou um feed RSS/Atom."><input type="url" autoFocus value={url} placeholder="https://exemplo.gov.br/noticias" onChange={(e) => setUrl(e.target.value)} /></Field></div>
            <div className="full"><Field label="Nome (opcional)" hint="Se vazio, usa o domínio."><input type="text" value={name} placeholder={url && isHttpUrl(url) ? hostname(url) : "Ex.: Agência de Notícias X"} onChange={(e) => setName(e.target.value)} /></Field></div>
          </div>
        )}
        <div className="form-grid">
          <Field label="Tipo" hint="‘Detectar’ testa o endereço e escolhe sozinho."><select value={type} onChange={(e) => setType(e.target.value)}><option value="auto">Detectar automaticamente</option><option value="rss">Feed RSS/Atom</option><option value="html">Página HTML</option></select></Field>
          <Field label="Esfera"><select value={sphere} onChange={(e) => setSphere(e.target.value)}>{Object.entries(SPHERE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Frequência da coleta automática"><select value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))}>{INTERVALS.map(([m, l]) => <option key={m} value={m}>{l}</option>)}</select></Field>
          <div className="row" style={{ alignItems: "flex-end", paddingBottom: 8 }}><label className="check"><input type="checkbox" checked={collectNow} onChange={(e) => setCollectNow(e.target.checked)} />Coletar imediatamente</label></div>
        </div>
        {type !== "rss" && <><div className="divider" style={{ margin: 0 }} /><CrawlFields crawl={crawl} onChange={setCrawl} /></>}
        {results.length > 0 && (
          <div className="col" style={{ gap: 6 }}>
            <div className="section-title" style={{ margin: 0 }}>Resultado</div>
            {results.map((r) => <div key={r.url} className="row gap-sm small"><Badge tone={r.ok ? "success" : "danger"}>{r.ok ? "ok" : "erro"}</Badge><span className="truncate grow" title={r.url}>{hostname(r.url)}</span><span className="muted">{r.msg}</span></div>)}
          </div>
        )}
        <div className="notice small"><Icon name="alert" size={16} /><span>Respeite os termos de uso de cada site. O sistema obedece ao robots.txt no rastreamento e não contorna bloqueios nem CAPTCHA.</span></div>
      </div>
    </Modal>
  );
}

function EditSource({ source, onClose, onDone }: { source: Source | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(source?.name ?? "");
  const [sphere, setSphere] = useState(source?.sphere ?? "outra");
  const [interval, setIntervalMin] = useState(source?.collect_interval_minutes ?? 360);
  const [crawl, setCrawl] = useState<CrawlConfig | null>(source?.meta?.crawl ?? null);
  const [busy, setBusy] = useState(false);
  if (!source) return null;
  const save = async () => {
    setBusy(true);
    try {
      const body: Record<string, unknown> = { name, sphere, collect_interval_minutes: interval };
      if (source.source_type === "html") body.crawl = crawl;
      await api.patch(`/api/v1/sources/${source.id}`, body);
      toast("Fonte atualizada.", "success"); onDone(); onClose();
    } catch (e) { toast(e instanceof ApiError ? e.message : "Erro ao salvar", "danger"); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={`Editar: ${source.name}`} wide footer={<><Button onClick={onClose}>Cancelar</Button><Button variant="primary" loading={busy} onClick={save}>Salvar</Button></>}>
      <div className="col" style={{ gap: 16 }}>
        <div className="small muted truncate">{source.url}</div>
        <div className="form-grid">
          <div className="full"><Field label="Nome"><input type="text" value={name} onChange={(e) => setName(e.target.value)} /></Field></div>
          <Field label="Esfera"><select value={sphere} onChange={(e) => setSphere(e.target.value)}>{Object.entries(SPHERE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Frequência da coleta"><select value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))}>{INTERVALS.map(([m, l]) => <option key={m} value={m}>{l}</option>)}{!INTERVALS.some((i) => i[0] === interval) && <option value={interval}>{interval} min</option>}</select></Field>
        </div>
        {source.source_type === "html" ? <><div className="divider" style={{ margin: 0 }} /><CrawlFields crawl={crawl} onChange={setCrawl} /></> : <div className="hint">O rastreamento de links só vale para fontes do tipo página HTML.</div>}
      </div>
    </Modal>
  );
}

export default function Sources() {
  const { version, track } = useRuns();
  const toast = useToast();
  const confirm = useConfirm();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Source | null>(null);
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);
  const list = useAsync(() => api.get<Page<Source>>(`/api/v1/sources${qs({ limit: 200 })}`), [version]);

  const rows = useMemo(() => (list.data?.items ?? []).filter((s) => {
    const t = q.trim().toLowerCase();
    if (t && !(s.name.toLowerCase().includes(t) || s.url.toLowerCase().includes(t))) return false;
    if (status === "falha") return s.consecutive_failures > 0;
    if (status === "inativa") return !s.active;
    return !status || s.validation_status === status;
  }), [list.data, q, status]);

  const act = async (id: number, fn: () => Promise<unknown>, ok: string) => {
    setBusyId(id);
    try { await fn(); toast(ok, "success"); list.reload(); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusyId(null); }
  };
  const validate = (s: Source) => act(s.id, () => api.post(`/api/v1/sources/${s.id}/validate`), "Validação concluída.");
  const collect = async (s: Source) => { await act(s.id, () => api.post("/api/v1/collection/run", { source_ids: [s.id] }), "Coleta iniciada."); track(); };
  const toggle = (s: Source) => act(s.id, () => api.patch(`/api/v1/sources/${s.id}`, { active: !s.active }), s.active ? "Fonte desativada." : "Fonte ativada.");
  const remove = async (s: Source) => {
    if (!(await confirm(<>Excluir a fonte <b>{s.name}</b>? {s.documents_count > 0 ? "Ela já tem documentos e não poderá ser excluída: desative-a em vez disso." : "Esta ação não pode ser desfeita."}</>, { danger: true, confirmLabel: "Excluir", title: "Excluir fonte" }))) return;
    act(s.id, () => api.del(`/api/v1/sources/${s.id}`), "Fonte excluída.");
  };
  const collectAll = async () => { try { await api.post("/api/v1/collection/run", {}); toast("Coleta de todas as fontes ativas iniciada.", "success"); track(); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } };

  return (
    <>
      <div className="page-head">
        <div className="grow"><h1>Fontes (URLs cadastradas)</h1><p>Todos os endereços monitorados. Cadastre um site ou feed e o sistema coleta, extrai o texto e mantém o histórico de versões.</p></div>
        <Button icon="play" onClick={collectAll}>Coletar todas</Button>
        <Button variant="primary" icon="plus" onClick={() => setAdding(true)}>Nova fonte</Button>
      </div>
      <div className="toolbar">
        <input className="search" type="search" placeholder="Buscar por nome ou endereço…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Buscar fontes" />
        <select value={status} onChange={(e) => setStatus(e.target.value)} aria-label="Filtrar por situação" style={{ width: 200 }}>
          <option value="">Todas as situações</option><option value="validada">Validadas</option><option value="nao_validada">Não validadas</option><option value="invalida">Inválidas</option><option value="candidata">Candidatas</option><option value="falha">Com falha de coleta</option><option value="inativa">Inativas</option>
        </select>
        <span className="muted small right">{rows.length} de {list.data?.total ?? 0}</span>
      </div>
      <Card pad={false}>
        {list.loading && !list.data ? <Spinner /> : list.error ? <div className="card-body"><ErrorBox message={list.error} onRetry={list.reload} /></div> :
          !rows.length ? <Empty icon="link" title={list.data?.total ? "Nenhuma fonte com esse filtro" : "Nenhuma fonte cadastrada ainda"}>{list.data?.total ? "Limpe a busca ou o filtro." : <>Clique em <b>Nova fonte</b> e cole a URL de um site ou feed.</>}</Empty> : (
            <div className="table-wrap"><table>
              <thead><tr><th>Fonte</th><th>Tipo</th><th>Situação</th><th>Docs</th><th>Última coleta</th><th>Frequência</th><th>Ativa</th><th style={{ textAlign: "right" }}>Ações</th></tr></thead>
              <tbody>{rows.map((s) => (
                <tr key={s.id} style={!s.active ? { opacity: .6 } : undefined}>
                  <td><div className="cell-title truncate">{s.name}</div><a className="cell-sub truncate" style={{ display: "block" }} href={s.url} target="_blank" rel="noreferrer" title={s.url}>{s.url}</a>{s.meta?.crawl && <span className="chip plain" title={`Profundidade ${s.meta.crawl.max_depth}, até ${s.meta.crawl.max_pages} páginas`}>rastreia links · prof. {s.meta.crawl.max_depth}</span>}</td>
                  <td><div>{s.source_type === "rss" ? "Feed RSS/Atom" : s.source_type === "html" ? "Página HTML" : s.source_type}</div><div className="cell-sub">{SPHERE_LABEL[s.sphere] ?? s.sphere}</div></td>
                  <td><Badge tone={vTone(s.validation_status)} title={s.validation_note ?? undefined}>{VALIDATION_LABEL[s.validation_status] ?? s.validation_status}</Badge>{s.consecutive_failures > 0 && <div className="small" style={{ color: "var(--danger)", marginTop: 3 }}>{s.consecutive_failures} falha(s) seguida(s)</div>}</td>
                  <td><b>{s.documents_count}</b></td>
                  <td className="small">{fmtRel(s.last_collected_at)}</td>
                  <td className="small">{intervalLabel(s.collect_interval_minutes)}</td>
                  <td><Toggle checked={s.active} onChange={() => toggle(s)} label={`Fonte ${s.name} ativa`} disabled={busyId === s.id} /></td>
                  <td><div className="row gap-sm" style={{ justifyContent: "flex-end" }}>
                    <button className="icon-btn" title="Coletar agora" aria-label={`Coletar ${s.name} agora`} disabled={busyId === s.id || !s.active} onClick={() => collect(s)}><Icon name="play" /></button>
                    <button className="icon-btn" title="Validar (testa o acesso e o formato)" aria-label={`Validar ${s.name}`} disabled={busyId === s.id} onClick={() => validate(s)}><Icon name="check" /></button>
                    <button className="icon-btn" title="Editar" aria-label={`Editar ${s.name}`} onClick={() => setEditing(s)}><Icon name="edit" /></button>
                    <button className="icon-btn" title="Excluir" aria-label={`Excluir ${s.name}`} onClick={() => remove(s)}><Icon name="trash" /></button>
                  </div></td>
                </tr>))}</tbody>
            </table></div>)}
      </Card>
      <NewSource open={adding} onClose={() => setAdding(false)} onDone={list.reload} />
      {editing && <EditSource key={editing.id} source={editing} onClose={() => setEditing(null)} onDone={list.reload} />}
    </>
  );
}
