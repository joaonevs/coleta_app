import { useState } from "react";
import { api, ApiError } from "../api";
import { useAsync } from "../hooks";
import { useRuns } from "../runs";
import type { SearchItem } from "../types";
import { Badge, Button, Card, ChipInput, Empty, ErrorBox, Field, Icon, Modal, Spinner, Toggle, useConfirm, useToast } from "../ui";
import { fmtRel } from "../utils";

function SearchForm({ item, onClose, onDone }: { item: SearchItem | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast();
  const [name, setName] = useState(item?.name ?? "");
  const [terms, setTerms] = useState<string[]>(item?.terms ?? []);
  const [desc, setDesc] = useState(item?.description ?? "");
  const [interval, setIntervalMin] = useState(item?.interval_minutes ?? 360);
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try {
      const body = { name: name.trim(), terms, description: desc.trim() || null, interval_minutes: interval };
      if (item) await api.patch(`/api/v1/searches/${item.id}`, body); else await api.post("/api/v1/searches", body);
      toast("Pesquisa salva.", "success"); onDone(); onClose();
    } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } finally { setBusy(false); }
  };
  return (
    <Modal open onClose={onClose} title={item ? "Editar pesquisa" : "Nova pesquisa temática"}
      footer={<><Button onClick={onClose}>Cancelar</Button><Button variant="primary" loading={busy} disabled={name.trim().length < 2 || !terms.length} onClick={save}>Salvar</Button></>}>
      <div className="col">
        <Field label="Nome"><input type="text" autoFocus value={name} placeholder="Ex.: Licitações públicas" onChange={(e) => setName(e.target.value)} /></Field>
        <Field label="Termos de busca" hint="Digite e pressione Enter. A descoberta procura qualquer um deles (sem diferenciar acentos nem maiúsculas)."><ChipInput value={terms} onChange={setTerms} placeholder="licitação, pregão, obras públicas…" /></Field>
        <Field label="Descrição (opcional)"><textarea rows={2} value={desc} onChange={(e) => setDesc(e.target.value)} /></Field>
        <Field label="Frequência de monitoramento"><select value={interval} onChange={(e) => setIntervalMin(Number(e.target.value))}><option value={60}>A cada hora</option><option value={360}>A cada 6 horas</option><option value={1440}>Todo dia</option><option value={10080}>Toda semana</option></select></Field>
      </div>
    </Modal>
  );
}

export default function Searches() {
  const { track } = useRuns();
  const toast = useToast();
  const confirm = useConfirm();
  const [form, setForm] = useState<SearchItem | null | "new">(null);
  const [quick, setQuick] = useState<string[]>([]);
  const list = useAsync(() => api.get<SearchItem[]>("/api/v1/searches"), []);
  const run = async (body: Record<string, unknown>) => {
    try { await api.post("/api/v1/discovery/run", body); toast("Descoberta iniciada. Veja o progresso no canto da tela.", "success"); track(); list.reload(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); }
  };
  const patch = async (s: SearchItem, body: Record<string, unknown>) => { try { await api.patch(`/api/v1/searches/${s.id}`, body); list.reload(); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } };
  const del = async (s: SearchItem) => { if (await confirm(<>Excluir a pesquisa <b>{s.name}</b>? Os documentos já coletados são mantidos.</>, { danger: true, confirmLabel: "Excluir" })) { try { await api.del(`/api/v1/searches/${s.id}`); list.reload(); } catch (e) { toast(e instanceof ApiError ? e.message : "Erro", "danger"); } } };
  return (
    <>
      <div className="page-head"><div className="grow"><h1>Pesquisas temáticas</h1><p>Defina temas e termos. A descoberta varre os feeds das fontes ativas e guarda o que casa com os termos.</p></div><Button variant="primary" icon="plus" onClick={() => setForm("new")}>Nova pesquisa</Button></div>
      <Card title="Descoberta rápida" className=""><div className="row wrap" style={{ alignItems: "flex-start" }}><div className="grow" style={{ minWidth: 260 }}><ChipInput value={quick} onChange={setQuick} placeholder="Digite termos e pressione Enter" /></div><Button variant="primary" icon="play" disabled={!quick.length} onClick={() => run({ terms: quick })}>Procurar agora</Button></div><p className="hint" style={{ marginTop: 8 }}>Procura nos feeds RSS das fontes ativas. Para sites sem feed, cadastre a fonte com rastreamento de links em <a href="#/fontes">Fontes</a>.</p></Card>
      <div style={{ height: 18 }} />
      {list.loading && !list.data ? <Spinner /> : list.error ? <ErrorBox message={list.error} onRetry={list.reload} /> : !list.data?.length ? <Card><Empty icon="search" title="Nenhuma pesquisa salva">Crie uma pesquisa para monitorar um tema continuamente.</Empty></Card> : (
        <div className="grid g2">{list.data.map((s) => (
          <Card key={s.id} title={s.name} actions={<><button className="icon-btn" aria-label={`Editar ${s.name}`} onClick={() => setForm(s)}><Icon name="edit" /></button><button className="icon-btn" aria-label={`Excluir ${s.name}`} onClick={() => del(s)}><Icon name="trash" /></button></>}>
            <div className="col">
              <div className="row wrap gap-sm">{s.terms.map((t) => <span className="chip plain" key={t}>{t}</span>)}</div>
              {s.description && <p className="muted small">{s.description}</p>}
              <div className="row between wrap"><span className="small muted">Última execução: {fmtRel(s.last_run_at)} · a cada {s.interval_minutes >= 1440 ? `${s.interval_minutes / 1440} dia(s)` : `${s.interval_minutes / 60} h`}</span>
                <span className="row gap-sm"><span className="small">Monitorar</span><Toggle checked={s.monitoring} onChange={(v) => patch(s, { monitoring: v })} label={`Monitorar ${s.name}`} /></span></div>
              <div><Button icon="play" onClick={() => run({ search_id: s.id })}>Executar descoberta</Button> {s.monitoring && <Badge tone="info">monitorando</Badge>}</div>
            </div>
          </Card>))}</div>)}
      {form && <SearchForm item={form === "new" ? null : form} onClose={() => setForm(null)} onDone={list.reload} />}
    </>
  );
}
