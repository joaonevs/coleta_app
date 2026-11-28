import { useState } from "react";
import { fmtVal } from "./utils";

export function BarChart({ data }: { data: { label: string; value: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div className="bars" role="img" aria-label="Gráfico de barras">
      {data.map((d) => (
        <div className="bar-col" key={d.label} title={`${d.label}: ${d.value}`}>
          <span className="bar-val">{d.value || ""}</span>
          <div className="bar" style={{ height: `${(d.value / max) * 100}%` }} />
          <span className="bar-lbl">{d.label}</span>
        </div>
      ))}
    </div>
  );
}

export function HBars({ data }: { data: { label: string; value: number }[] }) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div>
      {data.map((d) => (
        <div className="hbar" key={d.label}>
          <span className="truncate" title={d.label}>{d.label}</span>
          <div className="track"><i style={{ width: `${(d.value / max) * 100}%` }} /></div>
          <b>{d.value}</b>
        </div>
      ))}
    </div>
  );
}

/** Gráfico de linha de uma série temporal; pontos sem valor (null) interrompem a linha. */
export function LineChart({ points }: { points: { date: string; value: number | null }[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 760, H = 260, L = 56, R = 14, T = 14, B = 30;
  const vals = points.filter((p) => p.value != null).map((p) => p.value as number);
  if (vals.length < 1) return <div className="muted center">Sem pontos para exibir.</div>;
  let min = Math.min(...vals), max = Math.max(...vals);
  if (min === max) { min -= 1; max += 1; }
  const x = (i: number) => L + (points.length === 1 ? (W - L - R) / 2 : (i / (points.length - 1)) * (W - L - R));
  const y = (v: number) => T + (1 - (v - min) / (max - min)) * (H - T - B);
  let d = ""; let pen = false;
  points.forEach((p, i) => { if (p.value == null) { pen = false; return; } d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(p.value).toFixed(1)} `; pen = true; });
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((t) => min + t * (max - min));
  const xt = [0, Math.floor((points.length - 1) / 2), points.length - 1].filter((v, i, a) => a.indexOf(v) === i);
  const hp = hover != null ? points[hover] : null;
  return (
    <div style={{ position: "relative" }}>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Gráfico de linha da série"
        onMouseLeave={() => setHover(null)}
        onMouseMove={(e) => {
          const r = e.currentTarget.getBoundingClientRect();
          const px = ((e.clientX - r.left) / r.width) * W;
          setHover(Math.max(0, Math.min(points.length - 1, Math.round(((px - L) / (W - L - R)) * (points.length - 1)))));
        }}>
        {ticks.map((t, i) => (
          <g key={i}>
            <line x1={L} x2={W - R} y1={y(t)} y2={y(t)} stroke="var(--border)" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end" fontSize="11" fill="var(--muted)">{fmtVal(Number(t.toPrecision(5)))}</text>
          </g>
        ))}
        {xt.map((i) => <text key={i} x={x(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === points.length - 1 ? "end" : "middle"} fontSize="11" fill="var(--muted)">{points[i].date}</text>)}
        <path d={d} fill="none" stroke="var(--primary)" strokeWidth="2" strokeLinejoin="round" />
        {points.length <= 80 && points.map((p, i) => p.value != null && <circle key={i} cx={x(i)} cy={y(p.value)} r="2.6" fill="var(--primary)" />)}
        {hp && hp.value != null && hover != null && (
          <g><line x1={x(hover)} x2={x(hover)} y1={T} y2={H - B} stroke="var(--muted)" strokeDasharray="3 3" /><circle cx={x(hover)} cy={y(hp.value)} r="5" fill="var(--primary)" stroke="#fff" strokeWidth="2" /></g>
        )}
      </svg>
      {hp && <div className="small strong" style={{ position: "absolute", top: 0, right: 8, background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 8, padding: "4px 9px" }}>{hp.date}: {hp.value == null ? "sem valor" : fmtVal(hp.value)}</div>}
    </div>
  );
}
