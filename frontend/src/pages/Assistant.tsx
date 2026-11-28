import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import { useAsync } from "../hooks";
import { useRuns } from "../runs";
import type { ChatMessage, ChatSession, Citation, Config, Source, Suggestion } from "../types";
import { Badge, Button, Icon, Spinner, useConfirm, useToast } from "../ui";
import { cx, fmtDate, hostname } from "../utils";

const EXAMPLES = ["O que as fontes coletadas dizem sobre licitações?", "Quais são os assuntos mais recentes nos documentos coletados?", "Qual foi o último valor do IPCA?", "Há alguma menção a obras de saneamento?"];

/** Troca marcadores [D1]/[S1] por botões que levam à fonte citada. */
function Answer({ text, onCite }: { text: string; onCite: (id: string) => void }) {
  return (
    <div className="pre">
      {text.split(/(\[[DS]\d+\])/g).map((p, i) => {
        const m = /^\[([DS]\d+)\]$/.exec(p);
        return m ? <button key={i} className="cite" onClick={() => onCite(m[1])} title={`Ver a fonte ${m[1]}`}>{m[1]}</button> : <Fragment key={i}>{p}</Fragment>;
      })}
    </div>
  );
}

function Sources({ msgId, items, flash }: { msgId: number; items: Citation[]; flash: string | null }) {
  const [open, setOpen] = useState(false);
  useEffect(() => { if (flash && items.some((c) => c.id === flash)) setOpen(true); }, [flash, items]);
  if (!items.length) return null;
  return (
    <details className="sources-box" open={open} onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary style={{ padding: "9px 12px", cursor: "pointer", fontWeight: 600, fontSize: 13 }}>Fontes consultadas ({items.length})</summary>
      {items.map((c) => (
        <div className={cx("src", flash === c.id && "flash")} key={c.id} id={`src-${msgId}-${c.id}`}>
          <div className="row gap-sm wrap"><span className="cite" style={{ cursor: "default" }}>{c.id}</span><Badge>{c.kind === "serie" ? "série estatística" : "documento"}</Badge><b>{c.title || "(sem título)"}</b></div>
          <div className="small muted" style={{ margin: "3px 0" }}>{c.source_name ?? c.domain}{c.published_at ? ` · ${fmtDate(c.published_at, false)}` : ""}</div>
          <div className="pre small">{c.excerpt}</div>
          <div className="row gap-sm small" style={{ marginTop: 5 }}>
            {c.url && <a href={c.url} target="_blank" rel="noreferrer">Abrir original ↗</a>}
            {c.document_id != null && <a href={`#/documentos?open=${c.document_id}`}>Ver no sistema</a>}
            {c.series_code && <a href="#/dados">Ver em Dados estatísticos</a>}
          </div>
        </div>))}
    </details>
  );
}

function SuggestionPanel({ msg, onRegistered }: { msg: ChatMessage; onRegistered: () => void }) {
  const toast = useToast();
  const confirm = useConfirm();
  const { track } = useRuns();
  const [checked, setChecked] = useState<Set<string>>(() => new Set(msg.suggestions.filter((s) => s.reachable !== false).map((s) => s.url)));
  const [crawl, setCrawl] = useState(true);
  const [collect, setCollect] = useState(true);
  const [phase, setPhase] = useState<"ask" | "busy" | "done" | "declined">("ask");
  const [results, setResults] = useState<Record<string, string>>({});
  const sel = msg.suggestions.filter((s) => checked.has(s.url));
  const toggle = (u: string) => setChecked((p) => { const n = new Set(p); n.has(u) ? n.delete(u) : n.add(u); return n; });

  const register = async () => {
    const ok = await confirm(<div className="col"><p>Cadastrar {sel.length === 1 ? "este site" : `estes ${sel.length} sites`} como <b>nova base de informação</b>?</p><ul style={{ margin: 0, paddingLeft: 18 }}>{sel.map((s) => <li key={s.url}>{s.name} <span className="muted small">({hostname(s.url)})</span></li>)}</ul><p className="muted small">O sistema vai validar o endereço{collect ? " e coletar o conteúdo agora" : ""}. Respeite os termos de uso de cada site.</p></div>, { confirmLabel: "Sim, cadastrar", title: "Cadastrar novas bases?" });
    if (!ok) return;
    setPhase("busy");
    const ids: number[] = []; const out: Record<string, string> = {};
    for (const s of sel) {
      try {
        const body: Record<string, unknown> = { name: s.name, url: s.url, source_type: s.source_type_guess, sphere: "outra", collect_interval_minutes: 360 };
        if (crawl && s.source_type_guess === "html") body.crawl = { max_depth: 1, max_pages: 30, path_prefix: null, allowed_domains: [], scan_scripts: false };
        const src = await api.post<Source>("/api/v1/sources", body);
        const v = await api.post<Source>(`/api/v1/sources/${src.id}/validate`);
        if (v.validation_status === "invalida") out[s.url] = `cadastrado, mas a validação falhou (${v.validation_note ?? ""})`;
        else { out[s.url] = "cadastrado"; ids.push(src.id); }
      } catch (e) { out[s.url] = e instanceof ApiError && e.status === 409 ? "já estava cadastrado" : e instanceof ApiError ? e.message : "erro"; }
      setResults({ ...out });
    }
    if (collect && ids.length) { try { await api.post("/api/v1/collection/run", { source_ids: ids }); track(); toast("Coleta iniciada nas novas bases. Quando terminar, pergunte de novo.", "success"); } catch (e) { toast(e instanceof ApiError ? e.message : "Não foi possível iniciar a coleta", "danger"); } }
    setPhase("done"); onRegistered();
  };

  return (
    <div className="sugg-box">
      <div><strong>Onde pesquisar isso</strong><div className="small muted">A documentação coletada não cobre (por completo) esta pergunta. Estes sites podem ajudar. As sugestões não vêm da documentação coletada: confira antes de confiar.</div></div>
      {msg.suggestions.map((s: Suggestion) => (
        <label className="sugg" key={s.url} style={{ cursor: phase === "ask" ? "pointer" : "default" }}>
          {phase === "ask" && <input type="checkbox" checked={checked.has(s.url)} onChange={() => toggle(s.url)} aria-label={`Selecionar ${s.name}`} style={{ marginTop: 4 }} />}
          <div className="grow">
            <div className="row gap-sm wrap"><b>{s.name}</b>{s.reachable === true && <Badge tone="success">acessível agora</Badge>}{s.reachable === false && <Badge tone="warn" title="Não foi possível abrir agora; pode ser bloqueio temporário ou endereço mudou">acesso não confirmado</Badge>}<Badge>{s.origin === "modelo" ? "sugerido pela IA" : "catálogo interno"}</Badge></div>
            <a className="small" href={s.url} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()}>{s.url}</a>
            {s.reason && <div className="small muted">{s.reason}</div>}
            {results[s.url] && <div className="small strong" style={{ marginTop: 4 }}>→ {results[s.url]}</div>}
          </div>
        </label>))}
      {phase === "ask" && (
        <div className="col" style={{ gap: 8 }}>
          <div className="row wrap"><label className="check small"><input type="checkbox" checked={crawl} onChange={(e) => setCrawl(e.target.checked)} />Seguir links do site (1 nível)</label><label className="check small"><input type="checkbox" checked={collect} onChange={(e) => setCollect(e.target.checked)} />Coletar logo após cadastrar</label></div>
          <div className="row wrap"><strong className="grow">Deseja cadastrar os sites selecionados como novas bases de informação?</strong><Button variant="primary" icon="plus" disabled={!sel.length} onClick={register}>Sim, cadastrar ({sel.length})</Button><Button onClick={() => setPhase("declined")}>Agora não</Button></div>
        </div>)}
      {phase === "busy" && <div className="row gap-sm"><span className="spinner" /> Cadastrando e validando…</div>}
      {phase === "done" && <div className="notice"><Icon name="check" size={16} /><span>Pronto. Acompanhe a coleta no canto da tela; quando terminar, repita a pergunta. Veja as bases em <a href="#/fontes">Fontes</a>.</span></div>}
      {phase === "declined" && <div className="small muted">Tudo bem. Você pode cadastrar esses sites depois em <a href="#/fontes">Fontes</a>.</div>}
    </div>
  );
}

export default function Assistant() {
  const toast = useToast();
  const confirm = useConfirm();
  const cfg = useAsync(() => api.get<Config>("/api/v1/config/public"), []);
  const sessions = useAsync(() => api.get<ChatSession[]>("/api/v1/chat/sessions"), []);
  const [active, setActive] = useState<number | null>(null);
  const [msgs, setMsgs] = useState<ChatMessage[]>([]);
  const [text, setText] = useState("");
  const [sending, setSending] = useState(false);
  const [flash, setFlash] = useState<{ msg: number; id: string } | null>(null);
  const end = useRef<HTMLDivElement>(null);

  const open = useCallback(async (id: number | null) => {
    setActive(id); setMsgs([]);
    if (id == null) return;
    try { setMsgs((await api.get<{ messages: ChatMessage[] }>(`/api/v1/chat/sessions/${id}`)).messages); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); }
  }, [toast]);
  useEffect(() => { end.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [msgs.length, sending]);

  const send = async (question: string) => {
    const content = question.trim();
    if (!content || sending) return;
    setSending(true); setText("");
    const temp: ChatMessage = { id: -Date.now(), role: "user", content, citations: [], suggestions: [], meta: {}, created_at: new Date().toISOString() };
    setMsgs((m) => [...m, temp]);
    try {
      let sid = active;
      if (sid == null) { const s = await api.post<ChatSession>("/api/v1/chat/sessions", {}); sid = s.id; setActive(s.id); }
      const r = await api.post<{ user_message: ChatMessage; assistant_message: ChatMessage }>(`/api/v1/chat/sessions/${sid}/messages`, { content });
      setMsgs((m) => [...m.filter((x) => x.id !== temp.id), r.user_message, r.assistant_message]);
      sessions.reload();
    } catch (e) {
      setMsgs((m) => m.filter((x) => x.id !== temp.id)); setText(content);
      toast(e instanceof ApiError ? e.message : "Não foi possível obter a resposta.", "danger");
    } finally { setSending(false); }
  };
  const del = async (s: ChatSession) => {
    if (!(await confirm(<>Excluir a conversa <b>{s.title}</b>?</>, { danger: true, confirmLabel: "Excluir" }))) return;
    try { await api.del(`/api/v1/chat/sessions/${s.id}`); if (active === s.id) open(null); sessions.reload(); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); }
  };
  const cite = (msgId: number, id: string) => { setFlash({ msg: msgId, id }); setTimeout(() => document.getElementById(`src-${msgId}-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" }), 80); setTimeout(() => setFlash(null), 1800); };
  const llm = cfg.data?.llm;

  return (
    <>
      <div className="page-head"><div className="grow"><h1>Assistente IA</h1><p>Pergunte sobre o que foi coletado. As respostas citam trechos reais dos documentos; quando a documentação não basta, o assistente sugere onde pesquisar.</p></div>
        {llm && (llm.configured ? <Badge tone="success">IA: {llm.provider} · {llm.model}</Badge> : <Badge tone="warn" title="Sem modelo configurado: o assistente mostra os trechos mais relevantes, sem redigir a resposta.">Modo busca de trechos (sem IA generativa)</Badge>)}</div>
      <div className="chat">
        <div className="card chat-list">
          <Button variant="primary" icon="plus" style={{ width: "100%", marginBottom: 8 }} onClick={() => open(null)}>Nova conversa</Button>
          {sessions.loading && !sessions.data ? <Spinner /> : sessions.data?.map((s) => (
            <div key={s.id} className={cx("chat-item", active === s.id && "active")} onClick={() => open(s.id)} role="button" tabIndex={0} onKeyDown={(e) => { if (e.key === "Enter") open(s.id); }}>
              <span className="truncate grow" title={s.title}>{s.title}</span>
              <button className="icon-btn" aria-label={`Excluir conversa ${s.title}`} onClick={(e) => { e.stopPropagation(); del(s); }}><Icon name="trash" size={15} /></button>
            </div>))}
          {sessions.data && !sessions.data.length && <p className="muted small" style={{ padding: 8 }}>Suas conversas aparecem aqui.</p>}
        </div>
        <div className="card chat-main">
          <div className="chat-scroll" aria-live="polite">
            {!msgs.length && !sending && (
              <div className="col" style={{ margin: "auto", maxWidth: 560, textAlign: "center", alignItems: "center" }}>
                <div className="empty-ico" style={{ width: 60, height: 60, borderRadius: 18, background: "var(--primary-soft)", color: "var(--primary)", display: "grid", placeItems: "center" }}><Icon name="bot" size={30} /></div>
                <h2>Como posso ajudar?</h2>
                <p className="muted">Faço perguntas sobre os documentos e as séries estatísticas coletados, sempre citando as fontes.{llm && !llm.configured && <> Neste momento <b>nenhum modelo de IA está configurado</b>: mostro os trechos mais relevantes (veja Configurações).</>}</p>
                <div className="examples">{EXAMPLES.map((e) => <button key={e} className="example" onClick={() => send(e)}>{e}</button>)}</div>
              </div>)}
            {msgs.map((m) => m.role === "user" ? (
              <div key={m.id} className="msg user"><div className="bubble pre">{m.content}</div></div>
            ) : (
              <div key={m.id} className="msg bot">
                <div className="bubble">
                  <div className="row gap-sm wrap" style={{ marginBottom: 8 }}>
                    <Badge tone={m.meta.mode === "llm" ? "info" : "neutral"}>{m.meta.mode === "llm" ? `IA${m.meta.model ? ` · ${m.meta.model}` : ""}` : "busca de trechos"}</Badge>
                    {m.meta.sufficient === false && <Badge tone="warn">cobertura insuficiente</Badge>}
                    <span className="small muted">{fmtDate(m.created_at)}</span>
                  </div>
                  <Answer text={m.content} onCite={(id) => cite(m.id, id)} />
                  {m.meta.warning && <div className="notice warn small" style={{ marginTop: 8 }}>{m.meta.warning}</div>}
                  {m.meta.missing && <div className="small muted" style={{ marginTop: 8 }}>O que faltou: {m.meta.missing}</div>}
                </div>
                <Sources msgId={m.id} items={m.citations} flash={flash?.msg === m.id ? flash.id : null} />
                {m.suggestions.length > 0 && <SuggestionPanel msg={m} onRegistered={sessions.reload} />}
                <div className="row gap-sm small muted">
                  <button className="icon-btn" title="Copiar resposta" aria-label="Copiar resposta" onClick={() => { navigator.clipboard?.writeText(m.content); toast("Resposta copiada.", "success"); }}><Icon name="copy" size={15} /></button>
                  {m.meta.usage?.input_tokens != null && <span>{m.meta.usage.input_tokens} + {m.meta.usage.output_tokens ?? 0} tokens</span>}
                </div>
              </div>))}
            {sending && <div className="msg bot"><div className="bubble"><span className="typing" aria-label="Pensando"><i /><i /><i /></span></div></div>}
            <div ref={end} />
          </div>
          <form className="composer" onSubmit={(e) => { e.preventDefault(); send(text); }}>
            <textarea value={text} rows={1} placeholder="Escreva sua pergunta…" aria-label="Pergunta" maxLength={2000} disabled={sending}
              onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(text); } }} />
            <Button variant="primary" type="submit" icon="send" loading={sending} disabled={!text.trim()}>Enviar</Button>
          </form>
        </div>
      </div>
    </>
  );
}
