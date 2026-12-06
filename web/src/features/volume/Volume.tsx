import { useState } from "react";
import type { SweepRow } from "../../shared/types";
import { eur, num } from "../../shared/format";
import styles from "./Volume.module.css";

const LINES = [
  { key: "platform", label: "Platform", color: "var(--ink)", dash: "" },
  { key: "platform_no_onprem", label: "Without on-prem server", color: "var(--edge)", dash: "" },
  { key: "cloud_only", label: "All cloud", color: "var(--cloud)", dash: "6 4" },
  { key: "edge_only", label: "All edge", color: "var(--other)", dash: "6 4" },
];
const W = 720, H = 300, P = { l: 56, r: 170, t: 16, b: 40 };

/** Cost per 1,000 documents as daily volume grows: where the on-prem server starts to pay for itself. */
export function Volume({ rows }: { rows: SweepRow[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const xs = rows.map((r) => r.docs_per_day);
  const all = rows.flatMap((r) => LINES.map((l) => r.designs[l.key].cost_per_1k));
  const yMax = Math.ceil(Math.max(...all) / 200) * 200;
  const lx = (v: number) => Math.log(v / xs[0]) / Math.log(xs[xs.length - 1] / xs[0]);
  const x = (v: number) => P.l + lx(v) * (W - P.l - P.r);
  const y = (v: number) => P.t + (1 - v / yMax) * (H - P.t - P.b);
  const ticks = Array.from({ length: 5 }, (_, i) => (yMax / 4) * i);
  // End labels: keep each at its line's last point, pushed apart so none overlap.
  const ends = LINES.map((l) => ({ key: l.key, y: y(rows[rows.length - 1].designs[l.key].cost_per_1k) }))
    .sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 16);
  const labelY = Object.fromEntries(ends.map((e) => [e.key, e.y]));
  return (
    <figure className={styles.fig}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Cost per 1,000 documents against documents a day, four designs" onMouseLeave={() => setHover(null)}>
        {ticks.map((t) => (
          <g key={t}>
            <line x1={P.l} x2={W - P.r} y1={y(t)} y2={y(t)} className={styles.grid} />
            <text x={P.l - 8} y={y(t)} className={styles.tick} textAnchor="end" dominantBaseline="middle">{eur(t)}</text>
          </g>
        ))}
        {xs.map((v, i) => (
          <g key={v}>
            <text x={x(v)} y={H - P.b + 18} className={styles.tick} textAnchor="middle">{num(v)}</text>
            <rect x={x(v) - 18} y={P.t} width={36} height={H - P.t - P.b} fill="transparent" onMouseEnter={() => setHover(i)} />
          </g>
        ))}
        <text x={(P.l + W - P.r) / 2} y={H - 4} className={styles.axis} textAnchor="middle">documents a day (log scale)</text>
        {hover != null && <line x1={x(xs[hover])} x2={x(xs[hover])} y1={P.t} y2={H - P.b} className={styles.cross} />}
        {LINES.map((l) => {
          const pts = rows.map((r) => [x(r.docs_per_day), y(r.designs[l.key].cost_per_1k)]);
          const last = pts[pts.length - 1];
          return (
            <g key={l.key}>
              <polyline points={pts.map((p) => p.join(",")).join(" ")} fill="none" stroke={l.color} strokeWidth={2} strokeDasharray={l.dash} />
              {pts.map((p, i) => <circle key={i} cx={p[0]} cy={p[1]} r={hover === i ? 5 : 3.5} fill={l.color} stroke="var(--card)" strokeWidth={2} />)}
              <text x={last[0] + 10} y={labelY[l.key]} className={styles.label} dominantBaseline="middle">{l.label}</text>
            </g>
          );
        })}
      </svg>
      {hover != null && (
        <div className={styles.tip} role="status">
          <b className="num">{num(xs[hover])} documents a day</b>
          {LINES.map((l) => (
            <span key={l.key}><i style={{ background: l.color }} />{l.label}: <span className="num">{eur(rows[hover].designs[l.key].cost_per_1k)}</span></span>
          ))}
        </div>
      )}
      <details className={styles.data}>
        <summary>Show as a table</summary>
        <table>
          <thead><tr><th>Documents a day</th>{LINES.map((l) => <th key={l.key}>{l.label}</th>)}</tr></thead>
          <tbody>{rows.map((r) => <tr key={r.factor}><td>{num(r.docs_per_day)}</td>{LINES.map((l) => <td key={l.key}>{eur(r.designs[l.key].cost_per_1k)}</td>)}</tr>)}</tbody>
        </table>
      </details>
    </figure>
  );
}
