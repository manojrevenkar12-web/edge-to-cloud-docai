import type { Split } from "../../shared/types";
import { num, pct } from "../../shared/format";
import styles from "./Reading.module.css";

/** What Tesseract and the rules make of each kind of page, on this split's real OCR output. */
export function Reading({ s, quality }: { s: Split; quality: Record<string, string> }) {
  const rows = Object.entries(s.reading);
  const m = s.models;
  return (
    <div className={styles.grid}>
      <div className={styles.card}>
        <h3>Reading the page</h3>
        <table className={styles.table}>
          <thead><tr><th>Pages</th><th>Character errors</th><th>Rules got every field</th></tr></thead>
          <tbody>
            {rows.map(([q, v]) => (
              <tr key={q}>
                <th scope="row">{quality[q] ?? q}</th>
                <td className="num">{v.cer ? pct(v.cer.mean, 1) : "–"}</td>
                <td><span className={styles.track}><span style={{ width: `${100 * (v.rules_all_right.mean ?? 0)}%` }} /></span><span className="num">{pct(v.rules_all_right.mean)}</span></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className={styles.card}>
        <h3>The edge classifier</h3>
        <dl className={styles.facts}>
          <div><dt>int8 ONNX accuracy on OCR output</dt><dd className="num">{pct(m.edge_int8_acc.mean, 1)}</dd></div>
          <div><dt>fp32 accuracy</dt><dd className="num">{pct(m.edge_fp32_acc.mean, 1)}</dd></div>
          <div><dt>Model size, int8 vs fp32</dt><dd className="num">{num(m.edge_int8_kb.mean)} KB vs {num(m.edge_fp32_kb.mean)} KB</dd></div>
          <div><dt>Edge gate (set on a past quarter)</dt><dd className="num">classifier ≥ {s.gate.cls}, line confidence ≥ {s.gate.ocr}</dd></div>
          <div><dt>Gate on the past quarter</dt><dd className="num">{pct(s.gate.accept)} pass, {pct(s.gate.silent, 2)} of them wrong</dd></div>
        </dl>
      </div>
    </div>
  );
}
