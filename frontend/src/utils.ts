export const cx = (...a: (string | false | null | undefined)[]) => a.filter(Boolean).join(" ");

export function fmtDate(iso: string | null | undefined, withTime = true): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || /[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z");
  if (isNaN(d.getTime())) return "—";
  return d.toLocaleString("pt-BR", withTime ? { dateStyle: "short", timeStyle: "short" } : { dateStyle: "short" });
}

export function fmtRel(iso: string | null | undefined): string {
  if (!iso) return "nunca";
  const d = new Date(iso.endsWith("Z") || /[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + "Z").getTime();
  const s = Math.max(0, (Date.now() - d) / 1000);
  if (s < 60) return "agora há pouco";
  if (s < 3600) return `há ${Math.floor(s / 60)} min`;
  if (s < 86400) return `há ${Math.floor(s / 3600)} h`;
  return `há ${Math.floor(s / 86400)} d`;
}

export function fmtDuration(start: string | null, end: string | null): string {
  if (!start) return "—";
  const a = new Date(start.endsWith("Z") ? start : start + "Z").getTime();
  const b = end ? new Date(end.endsWith("Z") ? end : end + "Z").getTime() : Date.now();
  const s = Math.max(0, Math.round((b - a) / 1000));
  if (s < 60) return `${s}s`;
  return `${Math.floor(s / 60)}min ${s % 60}s`;
}

export const fmtNum = (n: number | null | undefined) => (n == null ? "—" : n.toLocaleString("pt-BR"));
export const fmtVal = (n: number | null) => (n == null ? "—" : n.toLocaleString("pt-BR", { maximumFractionDigits: 6 }));

export function hostname(url: string): string {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch { return url; }
}

export function isHttpUrl(s: string): boolean {
  try { const u = new URL(s.trim()); return u.protocol === "http:" || u.protocol === "https:"; } catch { return false; }
}

export function downloadCsv(filename: string, rows: Record<string, unknown>[]): void {
  if (!rows.length) return;
  const cols = Object.keys(rows[0]);
  const esc = (v: unknown) => {
    const s = v == null ? "" : String(v);
    return /[",;\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = "\uFEFF" + [cols.join(";"), ...rows.map((r) => cols.map((c) => esc(r[c])).join(";"))].join("\r\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.click();
  URL.revokeObjectURL(url);
}

export const KIND_LABEL: Record<string, string> = { coleta: "Coleta", descoberta: "Descoberta", ipeadata: "Dados estatísticos", verificacao: "Verificação" };
export const RUN_STATUS_LABEL: Record<string, string> = {
  pendente: "Na fila", executando: "Em andamento", concluida: "Concluída", concluida_com_erros: "Concluída com erros",
  falhou: "Falhou", interrompida: "Interrompida", cancelada: "Cancelada",
};
export const CLAIM_STATUS_LABEL: Record<string, string> = {
  nao_verificada: "Não verificada", corroborada: "Corroborada", contradita: "Contradita", parcialmente_corroborada: "Parcialmente corroborada",
  fora_de_contexto: "Fora de contexto", desatualizada: "Desatualizada", inconclusiva: "Inconclusiva", aguardando_revisao: "Aguardando revisão",
};
export const VALIDATION_LABEL: Record<string, string> = { nao_validada: "Não validada", validada: "Validada", invalida: "Inválida", candidata: "Candidata" };
export const SPHERE_LABEL: Record<string, string> = { federal: "Federal", estadual: "Estadual", municipal: "Municipal", privada: "Privada", outra: "Outra" };
export const RELATION_LABEL: Record<string, string> = { apoio: "Apoio", contradicao: "Contradição", contexto: "Contexto" };

export type Tone = "neutral" | "info" | "success" | "warn" | "danger";
export function runTone(s: string): Tone {
  return ({ concluida: "success", executando: "info", pendente: "neutral", concluida_com_erros: "warn", falhou: "danger", interrompida: "warn", cancelada: "neutral" } as Record<string, Tone>)[s] ?? "neutral";
}
export function claimTone(s: string): Tone {
  return ({ corroborada: "success", contradita: "danger", parcialmente_corroborada: "warn", fora_de_contexto: "warn", desatualizada: "warn", inconclusiva: "neutral", aguardando_revisao: "info", nao_verificada: "neutral" } as Record<string, Tone>)[s] ?? "neutral";
}
