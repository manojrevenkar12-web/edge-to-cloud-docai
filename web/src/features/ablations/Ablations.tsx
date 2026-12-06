import type { Split } from "../../shared/types";
import { num, pct } from "../../shared/format";
import styles from "./Ablations.module.css";

const COLS = [
  { key: "cost_rel", label: "Cost", fmt: (v: number | null) => pct(v, 0, true) },
  { key: "wrong_docs", label: "Wrong documents", fmt: (v: number | null) => num(v, 0, true) },
  { key: "silent_errors", label: "Wrong and unseen", fmt: (v: number | null) => num(v, 0, true) },
  { key: "clerk_hours", label: "Clerk hours", fmt: (v: number | null) => num(v, 0, true) },
  { key: "sla_miss", label: "Missed deadline", fmt: (v: number | null) => pct(v, 1, true) },
  { key: "residency_violations", label: "Residency breaches", fmt: (v: number | null) => num(v, 1, true) },
];

/** The platform with one switch changed, against the full platform on the same quarter. Positive is worse. */
export function Ablations({ s, names }: { s: Split; names: Record<string, string> }) {
  const rows = Object.keys(s.designs).filter((k) => k.startsWith("platform_"));
  const tone = (c: (typeof COLS)[number]["key"], v: number | null) => {
    if (v == null || Math.abs(v) < (c === "cost_rel" || c === "sla_miss" ? 0.005 : 0.5)) return styles.flat;
    return v > 0 ? styles.worse : styles.better;
  };
  return (
    <div className={styles.wrap}>
      <table className={styles.table}>
        <caption className="sr">Change against the full platform when one switch is changed</caption>
        <thead><tr><th scope="col">Switch changed</th>{COLS.map((c) => <th key={c.key} scope="col">{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((k) => (
            <tr key={k}>
              <th scope="row">{cap1(names[k].replace("Platform, ", "").replace("Platform without", "without"))}</th>
              {COLS.map((c) => {
                const ci = s.paired[`${k}.${c.key}`];
                return (
                  <td key={c.key} className={`num ${tone(c.key, ci.mean)}`} title={`95% interval ${c.fmt(ci.lo)} to ${c.fmt(ci.hi)}`}>
                    {c.fmt(ci.mean)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <p className={styles.note}>Per quarter, against the full platform on the same documents. Red is worse, green better; hover a cell for its interval.</p>
    </div>
  );
}

const cap1 = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);
