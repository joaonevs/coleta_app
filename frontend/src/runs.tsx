import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { api, ApiError } from "./api";
import type { Page, Run } from "./types";
import { Badge, Button, ProgressBar, useToast } from "./ui";
import { fmtDuration, fmtNum, KIND_LABEL, RUN_STATUS_LABEL, runTone } from "./utils";

interface Ctx { active: Run[]; version: number; track: () => void }
const RunsCtx = createContext<Ctx>({ active: [], version: 0, track: () => {} });
export const useRuns = () => useContext(RunsCtx);

/** Acompanha execuções em andamento (consulta a cada ~1,2 s enquanto houver alguma) e avisa quando terminam. */
export function RunsProvider({ children, enabled }: { children: ReactNode; enabled: boolean }) {
  const toast = useToast();
  const [active, setActive] = useState<Run[]>([]);
  const [version, setVersion] = useState(0);
  const prev = useRef<Map<number, Run>>(new Map());
  const fast = useRef(0); // até quando consultar rápido, mesmo sem execução ativa (logo após disparar uma)
  const timer = useRef<ReturnType<typeof setTimeout>>();
  const alive = useRef(true);

  const poll = useCallback(async () => {
    try {
      const r = await api.get<Page<Run>>("/api/v1/runs?active=true&limit=20");
      const now = new Map(r.items.map((x) => [x.id, x]));
      const finished = [...prev.current.keys()].filter((id) => !now.has(id));
      for (const id of finished) {
        try {
          const f = await api.get<Run>(`/api/v1/runs/${id}`);
          const label = KIND_LABEL[f.kind] ?? f.kind;
          if (f.status === "concluida") toast(`${label} concluída: ${fmtNum(f.items_new)} novo(s), ${fmtNum(f.items_unchanged)} sem mudança.`, "success");
          else if (f.status === "concluida_com_erros") toast(`${label} concluída com ${fmtNum(f.items_failed)} erro(s). Veja em Execuções.`, "warn");
          else if (f.status === "cancelada") toast(`${label} cancelada.`, "info");
          else toast(`${label}: ${RUN_STATUS_LABEL[f.status] ?? f.status}. ${f.progress_label ?? ""}`, "danger");
        } catch { /* ignora */ }
      }
      prev.current = now;
      if (alive.current) { setActive(r.items); if (finished.length) setVersion((v) => v + 1); }
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return; // a tela de login assume
    }
  }, [toast]);

  const running = useRef(false);
  const loopRef = useRef<() => void>();
  useEffect(() => {
    alive.current = true;
    if (!enabled) return;
    const loop = async () => {
      if (running.current || !alive.current) return; // um único laço por vez
      running.current = true;
      await poll();
      running.current = false;
      if (!alive.current) return;
      const busy = prev.current.size > 0 || Date.now() < fast.current;
      timer.current = setTimeout(loop, busy ? 1200 : 6000);
    };
    loopRef.current = loop;
    loop();
    return () => { alive.current = false; if (timer.current) clearTimeout(timer.current); };
  }, [enabled, poll]);

  /** Chame logo depois de disparar uma tarefa: passa a consultar rápido por ~15 s. */
  const track = useCallback(() => {
    fast.current = Date.now() + 15000;
    if (timer.current) clearTimeout(timer.current);
    setTimeout(() => loopRef.current?.(), 250);
  }, []);

  const value = useMemo(() => ({ active, version, track }), [active, version, track]);
  return <RunsCtx.Provider value={value}>{children}</RunsCtx.Provider>;
}

export function RunCard({ run, onCancel, onOpen }: { run: Run; onCancel?: (r: Run) => void; onOpen?: (r: Run) => void }) {
  const live = run.status === "executando" || run.status === "pendente";
  const params = run.params ?? {};
  const scope = run.kind === "ipeadata" ? (params.scope === "valores" ? "valores" : "catálogo") : null;
  return (
    <div className="run-card">
      <div className="row between wrap">
        <div className="row gap-sm">
          <strong>{KIND_LABEL[run.kind] ?? run.kind}{scope ? ` · ${scope}` : ""}</strong>
          <Badge tone={runTone(run.status)}>{RUN_STATUS_LABEL[run.status] ?? run.status}</Badge>
          <span className="muted small">#{run.id}</span>
        </div>
        <div className="row gap-sm">
          <span className="muted small">{fmtDuration(run.started_at ?? run.created_at, run.finished_at)}</span>
          {live && onCancel && <Button size="sm" variant="danger" icon="stop" disabled={run.cancel_requested} onClick={() => onCancel(run)}>{run.cancel_requested ? "Cancelando…" : "Parar"}</Button>}
          {onOpen && <Button size="sm" variant="ghost" onClick={() => onOpen(run)}>Detalhes</Button>}
        </div>
      </div>
      <ProgressBar value={run.progress} status={run.status} label={run.progress_label} />
      <div className="small muted truncate" title={run.progress_label ?? ""}>{run.progress_label ?? (live ? "Aguardando…" : "")}</div>
      <div className="counts">
        <span>lidos <b>{fmtNum(run.items_found)}</b></span><span>novos <b>{fmtNum(run.items_new)}</b></span>
        <span>atualizados <b>{fmtNum(run.items_updated)}</b></span><span>sem mudança <b>{fmtNum(run.items_unchanged)}</b></span>
        <span>erros <b style={run.items_failed ? { color: "var(--danger)" } : undefined}>{fmtNum(run.items_failed)}</b></span>
      </div>
    </div>
  );
}

/** Painel flutuante, visível em todas as telas, com as execuções em andamento. */
export function RunsDock({ onGo }: { onGo: () => void }) {
  const { active, track } = useRuns();
  const toast = useToast();
  if (!active.length) return null;
  const cancel = async (r: Run) => {
    try { await api.post(`/api/v1/runs/${r.id}/cancel`); toast("Cancelamento solicitado. A tarefa para no próximo passo.", "info"); track(); }
    catch (e) { toast(e instanceof ApiError ? e.message : "Falha ao cancelar", "danger"); }
  };
  return (
    <div className="dock" aria-label="Execuções em andamento">
      {active.slice(0, 3).map((r) => <RunCard key={r.id} run={r} onCancel={cancel} />)}
      {active.length > 3 && <Button size="sm" onClick={onGo}>+{active.length - 3} em andamento</Button>}
    </div>
  );
}
