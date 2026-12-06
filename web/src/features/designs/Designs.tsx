import { AnimatePresence, motion } from "framer-motion";
import { useMemo, useState } from "react";
import type { Split } from "../../shared/types";
import { eur, num, pct } from "../../shared/format";
import styles from "./Designs.module.css";

const METRICS = [
  { key: "wrong_doc_rate", label: "Wrong documents", fmt: (v: number | null) => pct(v, 2) },
  { key: "silent_errors", label: "Wrong and unseen", fmt: (v: number | null) => num(v) },
  { key: "cost_per_1k", label: "Cost per 1,000", fmt: (v: number | null) => eur(v) },
  { key: "clerk_hours", label: "Clerk hours", fmt: (v: number | null) => num(v) },
  { key: "sla_miss", label: "Missed deadline", fmt: (v: number | null) => pct(v, 1) },
  { key: "residency_violations", label: "Restricted sent to cloud", fmt: (v: number | null) => num(v, 1) },
];
const COLOR: Record<string, string> = { platform: "var(--ink)", manual: "var(--keyed)", cloud_only: "var(--cloud)", onprem_only: "var(--onprem)", edge_only: "var(--edge)" };

export function Designs({ s, names, what }: { s: Split; names: Record<string, string>; what: Record<string, string> }) {
  const [metric, setMetric] = useState(METRICS[0]);
  const rows = useMemo(() => Object.keys(s.designs).sort((a, b) => (s.designs[a][metric.key].mean ?? 0) - (s.designs[b][metric.key].mean ?? 0)), [s, metric]);
  const max = Math.max(...rows.map((d) => s.designs[d][metric.key].hi ?? s.designs[d][metric.key].mean ?? 0), 1e-9);
  return (
    <div className={styles.wrap}>
      <div className={styles.tabs} role="tablist" aria-label="Metric">
        {METRICS.map((m) => (
          <button key={m.key} role="tab" aria-selected={m.key === metric.key} className={m.key === metric.key ? styles.on : undefined} onClick={() => setMetric(m)}>{m.label}</button>
        ))}
      </div>
      <ol className={styles.list} aria-label={metric.label}>
        <AnimatePresence initial={false}>
          {rows.map((d) => {
            const c = s.designs[d][metric.key];
            const color = COLOR[d] ?? "var(--other)";
            return (
              <motion.li key={d} layout transition={{ duration: 0.25, ease: [0.4, 0, 0.2, 1] }} className={styles.row}>
                <div className={styles.name}><span className={d === "platform" ? styles.strong : undefined}>{names[d]}</span>{what[d] && <small>{what[d]}</small>}</div>
                <div className={styles.track} title={`${names[d]}: ${metric.fmt(c.mean)} (95% interval ${metric.fmt(c.lo)} to ${metric.fmt(c.hi)})`}>
                  <span className={styles.bar} style={{ width: `${(100 * Math.max(c.mean ?? 0, 0)) / max}%`, background: color }} />
                  {c.lo != null && c.hi != null && <span className={styles.ci} style={{ left: `${(100 * Math.max(c.lo, 0)) / max}%`, width: `${(100 * (c.hi - Math.max(c.lo, 0))) / max}%` }} />}
                </div>
                <span className={`${styles.value} num`}>{metric.fmt(c.mean)}</span>
              </motion.li>
            );
          })}
        </AnimatePresence>
      </ol>
      <p className={styles.note}>Bar: mean over {s.seeds.length} seeds; line: 95% interval. Lower is better on every metric here.</p>
    </div>
  );
}
