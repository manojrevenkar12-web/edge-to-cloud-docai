"""Builds README.md and web/public/data/report.json from reports/. Never edit those two files by hand."""
from __future__ import annotations

import json
import re
import sys

import yaml

from ..paths import CONFIG, REPORTS, ROOT
from . import lock
from .contract import evaluate

WEB_DATA = ROOT / "web" / "public" / "data"

NAMES = {
    "manual": "Today: clerks key every document",
    "cloud_only": "Everything to Azure Functions",
    "onprem_only": "Everything to the on-prem GPU server",
    "edge_only": "Everything on the office edge box",
    "platform": "**Platform**",
    "platform_no_gate": "Platform, no edge gate (every document to a model)",
    "platform_no_agreement": "Platform, no agreement check",
    "platform_no_validation": "Platform, no validators (accept every output)",
    "platform_static": "Platform, static routing by sensitivity",
    "platform_ignore_residency": "Platform, router ignores data residency",
    "platform_no_onprem": "Platform without the on-prem server",
}
WHAT = {
    "manual": "Clerks key reference, date, amount and organisation by hand, office hours only",
    "cloud_only": "OCR and a hosted open-weight model in an EU region; restricted documents are keyed by hand",
    "onprem_only": "OCR and a 24B open-weight model on one GPU server for every document",
    "edge_only": "OCR, int8 classifier and rules on a Jetson in each office; a 3B model for the rest",
    "platform": "Edge reads every page; rules plus validators finish most documents there; the rest go to the "
                "on-prem server or Azure by sensitivity, queue and deadline; a model's answer is accepted only "
                "when it agrees with an independent read or a validator proves it",
}
QUALITY = {"digital": "Digital (text layer)", "clean_scan": "Clean scan", "poor_scan": "Poor scan",
           "phone_photo": "Phone photo", "known_forms": "Known forms (all qualities)",
           "new_forms": "New forms (variant never seen)"}


def _load(name: str) -> dict | None:
    p = REPORTS / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def pct(v, d: int = 0, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{100 * abs(v):.{d}f}%"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def num(v, d: int = 0, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{abs(v):,.{d}f}"
    return ("+" if v >= 0 else "−") + s if sign else ("−" + s if v < 0 else s)


def eur(v, d: int = 0) -> str:
    return "–" if v is None else f"€{v:,.{d}f}"


def _table(head, rows, right=None) -> str:
    right = right if right is not None else set(range(1, len(head)))
    rule = "|" + "|".join("---:" if i in right else "---" for i in range(len(head))) + "|"
    return "\n".join(["| " + " | ".join(head) + " |", rule] + ["| " + " | ".join(r) + " |" for r in rows])


def m(r, d, k):
    return r["designs"][d][k]["mean"]


def designs_table(r: dict) -> str:
    rows = []
    for k in r["designs"]:
        rows.append([NAMES[k], pct(m(r, k, "wrong_doc_rate"), 2), num(m(r, k, "silent_errors")),
                     pct(m(r, k, "straight_through")), num(m(r, k, "clerk_hours")), eur(m(r, k, "cost_per_1k")),
                     pct(m(r, k, "sla_miss"), 1), num(m(r, k, "p95_interactive_s")),
                     num(m(r, k, "residency_violations"), 1)])
    return _table(["Design", "Documents with a wrong field", "Wrong and nobody looked", "Finished without a person",
                   "Clerk hours", "Cost per 1,000 documents", "Missed deadline", "Urgent p95 (s)",
                   "Restricted documents sent to the cloud"], rows)


def where_table(r: dict) -> str:
    rows = []
    for k in r["designs"]:
        rows.append([NAMES[k], pct(m(r, k, "share_edge")), pct(m(r, k, "share_onprem")), pct(m(r, k, "share_cloud")),
                     pct(m(r, k, "reviewed_share")), pct(m(r, k, "keyed_share")), eur(m(r, k, "fixed_eur")),
                     eur(m(r, k, "cloud_eur")), eur(m(r, k, "people_eur"))])
    return _table(["Design", "Model on edge", "Model on-prem", "Model in cloud", "Reviewed by a clerk",
                   "Keyed by hand", "Fixed (quarter)", "Cloud usage", "Clerk time"], rows)


def paired_table(r: dict) -> str:
    p = r["paired"]
    rows = [[f"Cost vs {NAMES[o]}", pct(p[f"cost_eur_rel_vs_{o}"]["mean"], 0, True),
             f"{pct(p[f'cost_eur_rel_vs_{o}']['lo'], 0, True)} to {pct(p[f'cost_eur_rel_vs_{o}']['hi'], 0, True)}"]
            for o in ("manual", "cloud_only", "onprem_only", "edge_only")]
    rows += [[f"Documents with a wrong field vs {NAMES[o]}", pct(p[f"wrong_docs_rel_vs_{o}"]["mean"], 0, True),
              f"{pct(p[f'wrong_docs_rel_vs_{o}']['lo'], 0, True)} to {pct(p[f'wrong_docs_rel_vs_{o}']['hi'], 0, True)}"]
             for o in ("manual", "edge_only")]
    c = p["clerk_hours_rel_vs_manual"]
    rows.append(["Clerk hours vs today", pct(c["mean"], 0, True),
                 f"{pct(c['lo'], 0, True)} to {pct(c['hi'], 0, True)}"])
    return _table(["Platform against", "Change", "95% interval over seeds"], rows)


def ablation_table(r: dict) -> str:
    p = r["paired"]
    rows = []
    for k in [k for k in r["designs"] if k.startswith("platform_")]:
        rows.append([NAMES[k].replace("Platform, ", "").replace("Platform without", "without"),
                     pct(p[f"{k}.cost_rel"]["mean"], 0, True), num(p[f"{k}.wrong_docs"]["mean"], 0, True),
                     num(p[f"{k}.silent_errors"]["mean"], 0, True), num(p[f"{k}.clerk_hours"]["mean"], 0, True),
                     pct(p[f"{k}.sla_miss"]["mean"], 1, True), num(p[f"{k}.residency_violations"]["mean"], 1, True)])
    return _table(["Switch changed", "Cost", "Wrong documents", "Wrong and unseen", "Clerk hours", "Missed deadline",
                   "Residency breaches"], rows)


def models_table(r: dict) -> str:
    mm = r["models"]
    rows = [["TF-IDF + logistic regression (on-prem / cloud)", pct(mm["large_acc"]["mean"], 1), "–", "–"],
            ["Hashed n-grams, ONNX fp32", pct(mm["edge_fp32_acc"]["mean"], 1), num(mm["edge_fp32_kb"]["mean"]),
             num(mm["edge_fp32_ms"]["mean"] * 1000, 0)],
            ["Hashed n-grams, ONNX int8 (edge)", pct(mm["edge_int8_acc"]["mean"], 1), num(mm["edge_int8_kb"]["mean"]),
             num(mm["edge_int8_ms"]["mean"] * 1000, 0)]]
    return _table(["Document-type classifier", "Accuracy on real OCR output", "Size (KB)", "µs per page (x86)"],
                  rows)


def reading_table(r: dict) -> str:
    rows = []
    for q, v in r["reading"].items():
        cer = v.get("cer")
        rows.append([QUALITY[q], pct(cer["mean"], 1) if cer else "–",
                     num(v["conf"]["mean"], 0) if "conf" in v else "–", pct(v["rules_all_right"]["mean"])])
    return _table(["Pages", "Tesseract character error rate", "Mean word confidence",
                   "Rules got every field right"], rows)


def sweep_table(dev: dict) -> str:
    rows = []
    for s in dev.get("sweep", []):
        d = s["designs"]
        rows.append([num(s["docs_per_day"]), eur(d["platform"]["cost_per_1k"]),
                     eur(d["platform_no_onprem"]["cost_per_1k"]), eur(d["cloud_only"]["cost_per_1k"]),
                     eur(d["edge_only"]["cost_per_1k"]), pct(d["platform"]["sla_miss"], 1),
                     pct(d["platform_no_onprem"]["sla_miss"], 1), pct(d["edge_only"]["sla_miss"], 1)])
    return _table(["Documents a day", "Platform €/1k", "Without on-prem €/1k", "All cloud €/1k", "All edge €/1k",
                   "Platform missed", "Without on-prem missed", "All edge missed"], rows)


def claims_md(claims: list[dict]) -> str:
    def f(v):
        return "–" if v is None else (f"{v:.4g}" if isinstance(v, float) else str(v))
    return _table(["", "Claim", "Value", "Against"],
                  [["✅" if c["passed"] else "❌", c["claim"], f(c["value"]), f(c["against"])] for c in claims],
                  right={2, 3})


def dev_vs_heldout(dev: dict, held: dict) -> str:
    rows = []
    for k, lab, fmt in (("wrong_doc_rate", "Documents with a wrong field", lambda v: pct(v, 2)),
                        ("silent_errors", "Wrong and nobody looked", num),
                        ("straight_through", "Finished without a person", pct),
                        ("cost_per_1k", "Cost per 1,000 documents", eur),
                        ("sla_miss", "Missed deadline", lambda v: pct(v, 1)),
                        ("residency_violations", "Restricted documents sent to the cloud", num)):
        rows.append([lab, fmt(m(dev, "platform", k)), fmt(m(held, "platform", k))])
    return _table(["Platform", "Development seeds", "Held-out seeds"], rows)


def shocks_md(split: str) -> str:
    w = yaml.safe_load((CONFIG / "world.yml").read_text(encoding="utf-8"))
    say = {"burst": lambda s: f"day {s['start'] + 1}: {s['client']} volume ×{s['factor']:g} for {s['days']} days",
           "new_forms": lambda s: f"from day 1: {s['client']} changes {s['share']:.0%} of its forms (labels the "
                                  "rules have never seen)",
           "outage": lambda s: f"day {s['start'] + 1}: the on-prem GPU server is down for {s['days']} day",
           "language": lambda s: f"from day 1: {s['client']} receives mostly German "
                                 f"({s['langs']['de']:.0%})"}
    return "\n".join(f"- {say[s['kind']](s)}" for s in w["shocks"][split])


def build() -> dict:
    dev = _load("dev")
    if dev is None:
        raise SystemExit("run `docai dev` first")
    held = _load("heldout")
    r = held or dev
    claims = evaluate(r, yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    p = r["paired"]
    v = {
        "primary_split": "five held-out seeds with shocks not seen while building, run once" if held
        else "the development seeds",
        "seeds": ", ".join(map(str, r["seeds"])), "arrivals": num(r["arrivals"]["mean"]),
        "designs_table": designs_table(r), "where_table": where_table(r), "paired_table": paired_table(r),
        "ablation_table": ablation_table(r), "models_table": models_table(r), "reading_table": reading_table(r),
        "sweep_table": sweep_table(dev), "claims": claims_md(claims),
        "claims_held": f"{sum(c['passed'] for c in claims)} of {len(claims)}",
        "dev_vs_heldout": dev_vs_heldout(dev, held) if held else "_Held-out not run yet._",
        "dev_shocks": shocks_md("dev"), "heldout_shocks": shocks_md("heldout"),
        "cost_vs_manual": pct(p["cost_eur_rel_vs_manual"]["mean"], 0, True),
        "clerk_vs_manual": pct(p["clerk_hours_rel_vs_manual"]["mean"], 0, True),
        "wrong_vs_manual": pct(p["wrong_docs_rel_vs_manual"]["mean"], 0, True),
        "wrong_platform": pct(m(r, "platform", "wrong_doc_rate"), 2),
        "wrong_manual": pct(m(r, "manual", "wrong_doc_rate"), 2),
        "wrong_cloud": pct(m(r, "cloud_only", "wrong_doc_rate"), 1),
        "wrong_onprem": pct(m(r, "onprem_only", "wrong_doc_rate"), 1),
        "auto_platform": pct(m(r, "platform", "straight_through")),
        "cost_platform": eur(m(r, "platform", "cost_per_1k")),
        "cost_manual": eur(m(r, "manual", "cost_per_1k")),
        "cost_no_onprem": eur(m(r, "platform_no_onprem", "cost_per_1k")),
        "miss_platform": pct(m(r, "platform", "sla_miss"), 1), "miss_manual": pct(m(r, "manual", "sla_miss"), 1),
        "no_agree_wrong": num(p["platform_no_agreement.wrong_docs"]["mean"], 0, True),
        "no_gate_cost": pct(p["platform_no_gate.cost_rel"]["mean"], 0, True),
        "gate_cls": f"{r['gate']['cls']:g}", "gate_ocr": f"{r['gate']['ocr']:g}",
        "gate_accept": pct(r["gate"]["accept"]), "gate_silent": pct(r["gate"]["silent"], 2),
        "sweep_max_docs": num(dev["sweep"][-1]["docs_per_day"]),
        "sweep_max_platform": eur(dev["sweep"][-1]["designs"]["platform"]["cost_per_1k"]),
        "sweep_max_no_onprem": eur(dev["sweep"][-1]["designs"]["platform_no_onprem"]["cost_per_1k"]),
        "int8_kb": num(r["models"]["edge_int8_kb"]["mean"]), "fp32_kb": num(r["models"]["edge_fp32_kb"]["mean"]),
    }
    text = (ROOT / "docs" / "README.template.md").read_text(encoding="utf-8")
    missing = sorted(set(re.findall(r"\{\{(\w+)\}\}", text)) - set(v))
    if missing:
        raise SystemExit(f"README template uses unknown variables: {missing}")
    readme = re.sub(r"\{\{(\w+)\}\}", lambda mm: v[mm.group(1)], text)
    web = {"primary": "heldout" if held else "dev", "dev": dev, "heldout": held, "claims": claims,
           "names": {k: n.strip("*") for k, n in NAMES.items()}, "what": WHAT, "quality": QUALITY}
    return {"readme": readme, "web": web, "primary": web["primary"]}


def render() -> None:
    w = build()
    (ROOT / "README.md").write_text(w["readme"], encoding="utf-8")
    WEB_DATA.mkdir(parents=True, exist_ok=True)
    (WEB_DATA / "report.json").write_text(json.dumps(w["web"], indent=1, default=float) + "\n", encoding="utf-8")
    print(f"README.md and web/public/data/report.json from {w['primary']} results", file=sys.stderr)


def check() -> int:
    held = _load("heldout")
    claims = evaluate(held or _load("dev"), yaml.safe_load((CONFIG / "evals.yml").read_text(encoding="utf-8")))
    for c in claims:
        print(f"{'PASS' if c['passed'] else 'FAIL'}  {c['id']}: {c['value']} vs {c['against']}")
    print(f"{sum(c['passed'] for c in claims)} of {len(claims)} claims hold on {'held-out' if held else 'dev'}")
    problems = lock.check()
    for q in problems:
        print(f"LOCK  {q}")
    return 1 if problems else 0
