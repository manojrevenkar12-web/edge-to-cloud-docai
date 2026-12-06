import { motion, useReducedMotion } from "framer-motion";
import type { Split } from "../../shared/types";
import { eur, num } from "../../shared/format";
import styles from "./Routing.module.css";

/** How 1,000 documents finished under each design: by rules on the edge, by a model (where), checked by a clerk,
 *  or keyed by hand; with the wrong documents and the cost beside each row. */
export const PARTS = [
  { key: "auto_rules", label: "Rules on the edge", color: "var(--rules)" },
  { key: "auto_edge_model", label: "Model on the edge", color: "var(--edge)" },
  { key: "auto_onprem_model", label: "Model on-prem", color: "var(--onprem)" },
  { key: "auto_cloud_model", label: "Model in the cloud", color: "var(--cloud)" },
  { key: "reviewed_share", label: "Checked by a clerk", color: "var(--clerk)" },
  { key: "keyed_share", label: "Keyed by hand", color: "var(--keyed)" },
] as const;
const ROWS = ["manual", "cloud_only", "onprem_only", "edge_only", "platform"];

export function Routing({ s, names }: { s: Split; names: Record<string, string> }) {
  const reduce = useReducedMotion();
  return (
    <figure className={styles.fig} aria-label="Where 1,000 documents finished, by design">
      <figcaption className={styles.cap}>Where 1,000 documents finished</figcaption>
      <ul className={styles.legend}>
        {PARTS.map((p) => <li key={p.key}><span style={{ background: p.color }} />{p.label}</li>)}
      </ul>
      <div className={styles.head}><span /><span /><span>Wrong</span><span>Cost</span></div>
      <ol className={styles.rows}>
        {ROWS.map((d, i) => {
          const v = s.designs[d];
          return (
            <li key={d} className={d === "platform" ? styles.primary : undefined}>
              <span className={styles.name}>{names[d]}</span>
              <span className={styles.bar} role="img" aria-label={PARTS.map((p) => `${p.label} ${num(1000 * (v[p.key].mean ?? 0))}`).join(", ")}>
                {PARTS.map((p, j) => {
                  const w = 100 * (v[p.key].mean ?? 0);
                  return w > 0 ? (
                    <motion.span key={p.key} style={{ background: p.color }} title={`${p.label}: ${num(w * 10)} of 1,000`}
                      initial={reduce ? false : { width: 0 }} animate={{ width: `${w}%` }}
                      transition={{ duration: 0.6, delay: reduce ? 0 : 0.15 + i * 0.07 + j * 0.03, ease: [0.2, 0, 0, 1] }} />
                  ) : null;
                })}
              </span>
              <span className={`${styles.wrong} num`}>{num(1000 * (v.wrong_doc_rate.mean ?? 0))}</span>
              <span className={`${styles.cost} num`}>{eur(v.cost_per_1k.mean)}</span>
            </li>
          );
        })}
      </ol>
      <p className={styles.note}>Wrong: documents per 1,000 that leave with a wrong field. Cost: per 1,000 documents, clerks, servers and cloud included.</p>
    </figure>
  );
}
