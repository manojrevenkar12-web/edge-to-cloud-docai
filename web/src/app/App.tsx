import { useState } from "react";
import type { Report } from "../shared/types";
import { useJSON } from "../shared/useJSON";
import { EmptyState, ErrorState, Skeleton } from "../shared/states";
import { eur, pct } from "../shared/format";
import { Routing } from "../features/routing/Routing";
import { Designs } from "../features/designs/Designs";
import { Ablations } from "../features/ablations/Ablations";
import { Volume } from "../features/volume/Volume";
import { Reading } from "../features/reading/Reading";
import { Claims } from "../features/claims/Claims";
import styles from "./App.module.css";

export function App({ url = "./data/report.json" }: { url?: string }) {
  const [state, retry] = useJSON<Report>(url, (d) => !d.dev);
  return (
    <div className={styles.page}>
      <header className={styles.top}>
        <span className={styles.brand}>edge-to-cloud-docai</span>
        <nav aria-label="Sections">
          <a href="#designs">Designs</a><a href="#ablations">What each part buys</a>
          <a href="#volume">Volume</a><a href="#reading">Reading</a><a href="#claims">Claims</a>
        </nav>
      </header>
      <main>
        {state.status === "loading" && <Skeleton label="Loading the report" />}
        {state.status === "error" && <ErrorState message={state.message} onRetry={retry} />}
        {state.status === "empty" && <EmptyState title="No results yet">Run <code>docai dev</code>, then <code>docai report</code>.</EmptyState>}
        {state.status === "ready" && <Console r={state.data} />}
      </main>
    </div>
  );
}

function Console({ r }: { r: Report }) {
  const [split, setSplit] = useState<"dev" | "heldout">(r.primary);
  const s = (split === "heldout" ? r.heldout : r.dev) ?? r.dev;
  const d = s.designs, p = s.paired;
  return (
    <>
      <section className={styles.hero}>
        <div className={styles.heroText}>
          <h1>Read on the edge. Trust only what is checked.</h1>
          <p className={styles.lede}>
            Four public bodies, a quarter of grant applications, invoices, claims and complaints in three languages.
            Most pages are finished on a box in the office by OCR, rules and validators; the rest go on-prem or to
            an EU cloud region by sensitivity and deadline. Against clerks keying everything, cost falls{" "}
            <b className="num">{pct(-(p.cost_eur_rel_vs_manual.mean ?? 0), 0)}</b> and{" "}
            <span className="num">{pct(d.platform.wrong_doc_rate.mean, 2)}</span> of documents leave with a wrong
            field, against <span className="num">{pct(d.manual.wrong_doc_rate.mean, 2)}</span>. No restricted page
            reaches the cloud.
          </p>
          {r.heldout && (
            <div className={styles.split} role="radiogroup" aria-label="Which seeds">
              {(["heldout", "dev"] as const).map((k) => (
                <button key={k} role="radio" aria-checked={split === k} className={split === k ? styles.on : undefined} onClick={() => setSplit(k)}>
                  {k === "heldout" ? "Held-out seeds, run once" : "Development seeds"}
                </button>
              ))}
            </div>
          )}
        </div>
        <Routing s={s} names={r.names} />
      </section>

      <section id="designs" className={styles.section}>
        <h2>Every design, the same documents</h2>
        <p className={styles.lead}>A model on its own is cheaper than clerks and wrong far more often. What makes the platform accurate is the second read: a model's answer counts only when the rules or a validator agree.</p>
        <Designs s={s} names={r.names} what={r.what} />
      </section>

      <section id="ablations" className={styles.section}>
        <h2>Take one part away</h2>
        <p className={styles.lead}>Without the edge gate every page waits for a model; without the agreement check wrong answers go straight out; a router that ignores residency looks harmless until the day the on-prem server is down (the held-out quarter has one).</p>
        <Ablations s={s} names={r.names} />
      </section>

      {r.dev.sweep && (
        <section id="volume" className={styles.section}>
          <h2>When does the on-prem server pay?</h2>
          <p className={styles.lead}>At today's volume the GPU server costs more than it saves: without it the platform runs at {eur(d.platform_no_onprem.cost_per_1k.mean)} per 1,000 documents instead of {eur(d.platform.cost_per_1k.mean)}. Development seeds, every client's volume multiplied.</p>
          <Volume rows={r.dev.sweep} />
        </section>
      )}

      <section id="reading" className={styles.section}>
        <h2>What the edge actually reads</h2>
        <Reading s={s} quality={r.quality} />
      </section>

      <section id="claims" className={styles.section}>
        <h2>Claims written before the held-out run</h2>
        <Claims claims={r.claims} primary={r.primary} />
      </section>
      <footer className={styles.foot}>Generated documents and simulated model quality, real OCR and real routing code. See the README for what is simulated.</footer>
    </>
  );
}
