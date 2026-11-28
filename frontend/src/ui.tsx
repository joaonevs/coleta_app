import { createContext, useCallback, useContext, useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import { cx, type Tone } from "./utils";

/* ---------------------------------------------------------------- ícones */
const P: Record<string, string> = {
  home: "M3 11.5 12 4l9 7.5M5.5 10v9.5h13V10",
  link: "M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1",
  activity: "M3 12h4l3-8 4 16 3-8h4",
  file: "M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h6",
  search: "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-4-4",
  shield: "M12 3l8 3v6c0 4.5-3.2 7.6-8 9-4.8-1.4-8-4.5-8-9V6zM9 12l2 2 4-4",
  chart: "M4 20V4M4 20h16M8 16v-5M12 16V8M16 16v-3",
  bot: "M12 3v3M8 6h8a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3zM9 12v1M15 12v1M9 16h6",
  settings: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19 12a7 7 0 0 0-.1-1.3l2-1.5-2-3.4-2.3.9a7 7 0 0 0-2.2-1.3L14 3h-4l-.4 2.4a7 7 0 0 0-2.2 1.3l-2.3-.9-2 3.4 2 1.5a7 7 0 0 0 0 2.6l-2 1.5 2 3.4 2.3-.9a7 7 0 0 0 2.2 1.3L10 21h4l.4-2.4a7 7 0 0 0 2.2-1.3l2.3.9 2-3.4-2-1.5c.1-.4.1-.9.1-1.3z",
  plus: "M12 5v14M5 12h14",
  trash: "M4 7h16M10 11v6M14 11v6M6 7l1 12a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-12M9 7V4h6v3",
  play: "M7 4.5v15l12-7.5z",
  stop: "M6 6h12v12H6z",
  refresh: "M20 11a8 8 0 0 0-14.5-4M4 4v4h4M4 13a8 8 0 0 0 14.5 4M20 20v-4h-4",
  ext: "M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5",
  x: "M6 6l12 12M18 6L6 18",
  send: "M4 12l16-8-6 16-2.5-6.5z",
  sparkles: "M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8zM18 15l.8 2.2L21 18l-2.2.8L18 21l-.8-2.2L15 18l2.2-.8z",
  globe: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c2.5 2.7 3.8 5.7 3.8 9S14.5 18.300 12 21c-2.500-2.700-3.800-5.700-3.800-9S9.500 5.700 12 3z",
  alert: "M12 4l9 16H3zM12 10v4M12 17.500v.01",
  check: "M5 12.500l4.500 4.500L19 7.500",
  down: "M6 9l6 6 6-6",
  sun: "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2v2M12 20v2M4.900 4.900l1.400 1.400M17.700 17.700l1.400 1.400M2 12h2M20 12h2M4.900 19.100l1.400-1.400M17.700 6.300l1.400-1.400",
  moon: "M20 14.500A8 8 0 0 1 9.500 4 8 8 0 1 0 20 14.500z",
  db: "M4 6c0-1.700 3.600-3 8-3s8 1.300 8 3-3.600 3-8 3-8-1.300-8-3zM4 6v12c0 1.700 3.600 3 8 3s8-1.300 8-3V6M4 12c0 1.700 3.600 3 8 3s8-1.300 8-3",
  edit: "M4 20h4L19 9a2.800 2.800 0 0 0-4-4L4 16zM14 6l4 4",
  download: "M12 4v11M7 11l5 5 5-5M5 20h14",
  copy: "M9 9h10v11H9zM5 15V4h10",
  clock: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  menu: "M4 6h16M4 12h16M4 18h16",
  key: "M15 9a4 4 0 1 0-3.900 5L4 21h3v-2h2v-2h2l1.600-1.600A4 4 0 0 0 15 9zM16 8h.01",
  logout: "M10 5H5v14h5M15 8l4 4-4 4M19 12H9",
  list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  filter: "M4 5h16l-6 7v6l-4 2v-8z",
  eye: "M2 12s3.500-7 10-7 10 7 10 7-3.500 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
};

export function Icon({ name, size = 18 }: { name: string; size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">
      <path d={P[name] ?? P.alert} />
    </svg>
  );
}

/* ---------------------------------------------------------------- básicos */
interface BtnProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "ghost" | "danger" | "subtle"; size?: "sm" | "md"; loading?: boolean; icon?: string;
}
export function Button({ variant = "subtle", size = "md", loading, icon, children, className, disabled, ...rest }: BtnProps) {
  return (
    <button {...rest} disabled={disabled || loading} className={cx("btn", `btn-${variant}`, size === "sm" && "btn-sm", className)}>
      {loading ? <span className="spinner" aria-hidden /> : icon ? <Icon name={icon} size={size === "sm" ? 15 : 17} /> : null}
      {children}
    </button>
  );
}

export function Badge({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span className={cx("badge", `badge-${tone}`)} title={title}>{children}</span>;
}

export function Card({ title, actions, children, pad = true, className }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; pad?: boolean; className?: string }) {
  return (
    <section className={cx("card", className)}>
      {(title || actions) && <header className="card-head"><h3>{title}</h3><div className="row gap-sm">{actions}</div></header>}
      <div className={pad ? "card-body" : undefined}>{children}</div>
    </section>
  );
}

export function Spinner({ label }: { label?: string }) {
  return <div className="center muted" role="status"><span className="spinner lg" />{label && <span>{label}</span>}</div>;
}

export function Empty({ icon = "file", title, children }: { icon?: string; title: string; children?: ReactNode }) {
  return <div className="empty"><div className="empty-ico"><Icon name={icon} size={26} /></div><strong>{title}</strong>{children && <p className="muted">{children}</p>}</div>;
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return <div className="errorbox" role="alert"><Icon name="alert" /><span>{message}</span>{onRetry && <Button size="sm" onClick={onRetry}>Tentar de novo</Button>}</div>;
}

export function Field({ label, hint, children, error }: { label: string; hint?: ReactNode; children: ReactNode; error?: string }) {
  return <label className="field"><span className="field-label">{label}</span>{children}{hint && <span className="hint">{hint}</span>}{error && <span className="field-err">{error}</span>}</label>;
}

export function Toggle({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label?: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} className={cx("toggle", checked && "on")} onClick={() => onChange(!checked)}>
      <span />
    </button>
  );
}

/** Progresso de 0 a 100%. `value=null` = indeterminado (total desconhecido). */
export function ProgressBar({ value, status, label, compact }: { value: number | null; status?: string; label?: string | null; compact?: boolean }) {
  const done = status === "concluida" || status === "concluida_com_erros";
  const bad = status === "falhou";
  const stopped = status === "cancelada" || status === "interrompida";
  const queued = status === "pendente";
  const indet = value == null && !done && !bad && !stopped && !queued;
  const pct = done ? 100 : Math.max(0, Math.min(100, value ?? 0));
  return (
    <div className={cx("progress", compact && "compact")}>
      <div className="progress-track" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={indet ? undefined : Math.round(pct)} aria-label={label ?? "Progresso"}>
        <div className={cx("progress-fill", indet && "indet", done && (status === "concluida" ? "ok" : "warn"), bad && "bad", stopped && "stop")} style={indet ? undefined : { width: `${pct}%` }} />
      </div>
      <span className="progress-pct">{indet ? "…" : queued ? "fila" : `${Math.round(pct)}%`}</span>
    </div>
  );
}

export function Tabs<T extends string>({ tabs, value, onChange }: { tabs: { id: T; label: string; badge?: number }[]; value: T; onChange: (v: T) => void }) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className={cx("tab", value === t.id && "active")} onClick={() => onChange(t.id)}>
          {t.label}{t.badge ? <span className="tab-badge">{t.badge}</span> : null}
        </button>
      ))}
    </div>
  );
}

export function ChipInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const [text, setText] = useState("");
  const add = () => {
    const parts = text.split(/[,\n]/).map((s) => s.trim()).filter(Boolean);
    if (parts.length) onChange([...new Set([...value, ...parts])]);
    setText("");
  };
  return (
    <div className="chips-input">
      {value.map((t) => <span className="chip" key={t}>{t}<button type="button" aria-label={`Remover ${t}`} onClick={() => onChange(value.filter((x) => x !== t))}><Icon name="x" size={12} /></button></span>)}
      <input value={text} placeholder={value.length ? "" : placeholder} onChange={(e) => setText(e.target.value)} onBlur={add}
        onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } else if (e.key === "Backspace" && !text && value.length) onChange(value.slice(0, -1)); }} />
    </div>
  );
}

/* ---------------------------------------------------------------- modal / gaveta */
export function Modal({ open, title, onClose, children, footer, wide }: { open: boolean; title: string; onClose: () => void; children: ReactNode; footer?: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const prev = document.activeElement as HTMLElement | null;
    const on = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", on);
    ref.current?.querySelector<HTMLElement>("input,textarea,select,button")?.focus();
    return () => { window.removeEventListener("keydown", on); prev?.focus?.(); };
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="backdrop" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className={cx("modal", wide && "wide")} role="dialog" aria-modal="true" aria-label={title} ref={ref}>
        <header className="modal-head"><h3>{title}</h3><button className="icon-btn" aria-label="Fechar" onClick={onClose}><Icon name="x" /></button></header>
        <div className="modal-body">{children}</div>
        {footer && <footer className="modal-foot">{footer}</footer>}
      </div>
    </div>
  );
}

export function Drawer({ open, title, onClose, children }: { open: boolean; title: ReactNode; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    if (!open) return;
    const on = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="backdrop drawer-bd" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <aside className="drawer" role="dialog" aria-modal="true">
        <header className="modal-head"><h3>{title}</h3><button className="icon-btn" aria-label="Fechar" onClick={onClose}><Icon name="x" /></button></header>
        <div className="drawer-body">{children}</div>
      </aside>
    </div>
  );
}

/* ---------------------------------------------------------------- avisos e confirmação */
interface Toast { id: number; msg: string; tone: Tone }
const ToastCtx = createContext<(msg: string, tone?: Tone) => void>(() => {});
export const useToast = () => useContext(ToastCtx);

type Confirmer = (message: ReactNode, opts?: { confirmLabel?: string; danger?: boolean; title?: string }) => Promise<boolean>;
const ConfirmCtx = createContext<Confirmer>(async () => false);
export const useConfirm = () => useContext(ConfirmCtx);

export function Providers({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const next = useRef(1);
  const toast = useCallback((msg: string, tone: Tone = "info") => {
    const id = next.current++;
    setToasts((t) => [...t, { id, msg, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), tone === "danger" ? 7000 : 4200);
  }, []);
  const [ask, setAsk] = useState<null | { message: ReactNode; confirmLabel: string; danger: boolean; title: string; resolve: (v: boolean) => void }>(null);
  const confirm = useCallback<Confirmer>((message, opts) => new Promise((resolve) => {
    setAsk({ message, confirmLabel: opts?.confirmLabel ?? "Confirmar", danger: !!opts?.danger, title: opts?.title ?? "Confirmação", resolve });
  }), []);
  const close = (v: boolean) => { ask?.resolve(v); setAsk(null); };
  return (
    <ToastCtx.Provider value={toast}>
      <ConfirmCtx.Provider value={confirm}>
        {children}
        <div className="toasts" aria-live="polite">
          {toasts.map((t) => <div key={t.id} className={cx("toast", `toast-${t.tone}`)}>{t.msg}</div>)}
        </div>
        <Modal open={!!ask} title={ask?.title ?? ""} onClose={() => close(false)}
          footer={<><Button onClick={() => close(false)}>Cancelar</Button><Button variant={ask?.danger ? "danger" : "primary"} onClick={() => close(true)}>{ask?.confirmLabel}</Button></>}>
          <div>{ask?.message}</div>
        </Modal>
      </ConfirmCtx.Provider>
    </ToastCtx.Provider>
  );
}
