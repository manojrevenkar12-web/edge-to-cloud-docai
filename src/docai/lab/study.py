"""The study: for each seed, render and OCR the documents, train the classifiers, set the edge gate on a past
quarter, then run every design over the same arrivals."""
from __future__ import annotations

import statistics
import sys
from functools import lru_cache

import numpy as np
from scipy import stats

from ..config import lab, targets, world
from ..docs.generate import TYPES
from ..extract.rules import correct
from ..models.classify import predict, train
from ..route.gate import Gate, calibrate
from ..world.pool import build
from ..world.sim import arrivals, run

METRICS = ("field_accuracy", "wrong_doc_rate", "wrong_docs", "silent_error_rate", "silent_errors",
           "straight_through", "reviewed_share", "keyed_share", "clerk_hours", "residency_violations", "cost_eur",
           "cost_per_1k", "cloud_eur", "fixed_eur", "people_eur", "sla_miss", "sla_miss_interactive",
           "p95_interactive_s", "median_hours", "share_edge", "share_onprem", "share_cloud", "unseen_docs",
           "unseen_silent", "restricted_docs", "docs", "auto_rules", "auto_edge_model", "auto_onprem_model",
           "auto_cloud_model")
QUALITIES = ("digital", "clean_scan", "poor_scan", "phone_photo")


def designs(L: dict) -> dict:
    out = dict(L["designs"])
    for k, v in L["ablations"].items():
        d = dict(L["designs"][L["primary"]])
        d.update(v)
        out[k] = d
    return out


def annotate(pool: list[dict], large, edge) -> dict:
    """Adds model predictions to each record and returns the model scorecard on this pool's real OCR text."""
    X = [d["text"] for d in pool]
    y = [d["type"] for d in pool]
    pl, _ = predict(large, X)
    pe, ce = predict(edge, X, precision="int8")
    pf, _ = predict(edge, X, precision="fp32")
    for d, a, b, c in zip(pool, pl, pe, ce, strict=True):
        d["pred_large"], d["pred_edge"], d["p_edge"] = a, b, float(c)
        d["rules_pred"] = b  # the rules ran on the edge with the edge model's type
    acc = lambda p: float(np.mean([a == b for a, b in zip(p, y, strict=True)]))  # noqa: E731
    return {"large_acc": acc(pl), "edge_int8_acc": acc(pe), "edge_fp32_acc": acc(pf),
            "edge_int8_kb": edge.sizes["int8"] / 1024, "edge_fp32_kb": edge.sizes["fp32"] / 1024,
            "edge_int8_ms": edge.latency_ms(X[:60], "int8"), "edge_fp32_ms": edge.latency_ms(X[:60], "fp32")}


def reading(pool: list[dict]) -> dict:
    """OCR and rules quality by scan quality and by known vs new forms (doc level, this seed)."""
    out = {}
    for q in QUALITIES:
        ds = [d for d in pool if d["quality"] == q]
        if ds:
            out[q] = {"n": len(ds), "cer": statistics.mean(d["cer"] for d in ds),
                      "conf": statistics.mean(d["ocr_conf"] for d in ds),
                      "rules_all_right": statistics.mean(all(correct(d["rules"], d["truth"], d["type"]).values())
                                                         for d in ds)}
    for name, vs in (("known_forms", (0, 1)), ("new_forms", (2,))):
        ds = [d for d in pool if d["variant"] in vs]
        if ds:
            out[name] = {"n": len(ds), "rules_all_right": statistics.mean(
                all(correct(d["rules"], d["truth"], d["type"]).values()) for d in ds)}
    return out


@lru_cache(maxsize=1)
def gate_for() -> tuple[Gate, dict]:
    W, L = world(), lab()
    s = L["calibration_seed"]
    pool = build(W, "dev", s, L["calibration_docs"])
    large, edge = train(W, s)
    annotate(pool, large, edge)
    return calibrate(pool, L["gate_grid"], L["target_silent_error"] * L["calibration_margin"])


def run_seed(split: str, seed: int) -> dict:
    W, T, L = world(), targets(), lab()
    gate, cal = gate_for()
    pool = build(W, split, seed)
    large, edge = train(W, seed)
    models = annotate(pool, large, edge)
    arr = arrivals(W, split, seed, pool)
    out = {"seed": seed, "models": models, "reading": reading(pool), "gate": {"cls": gate.cls, "ocr": gate.ocr,
                                                                                **cal},
           "arrivals": len(arr), "designs": {}}
    for name, d in designs(L).items():
        o = run(W, T, L, split, seed, pool, arr, gate, d)
        out["designs"][name] = {k: o[k] for k in METRICS}
        print(f"[{split}] seed {seed} {name:26s} acc {o['field_accuracy']:.4f} silent {o['silent_errors']:4d} "
              f"auto {o['straight_through']:.2f} €/1k {o['cost_per_1k']:7.1f} clerk h {o['clerk_hours']:6.0f} "
              f"SLA miss {o['sla_miss']:.3f} viol {o['residency_violations']}", file=sys.stderr)
    return out


def _ci(x) -> dict:
    a = np.asarray([v for v in x if v is not None], dtype=float)
    if len(a) == 0:
        return {"mean": None, "lo": None, "hi": None, "n": 0}
    m = float(a.mean())
    if len(a) < 2:
        return {"mean": m, "lo": m, "hi": m, "n": 1}
    h = float(stats.t.ppf(0.975, len(a) - 1) * a.std(ddof=1) / np.sqrt(len(a)))
    return {"mean": m, "lo": m - h, "hi": m + h, "n": len(a)}


def _rel(a, b) -> float | None:
    return (a - b) / b if b else None


def aggregate(split: str, L: dict, runs: list[dict]) -> dict:
    names = list(runs[0]["designs"])
    D = {n: {m: _ci([r["designs"][n][m] for r in runs]) for m in METRICS} for n in names}
    p, base, prim = {}, L["baseline"], L["primary"]
    for m in ("cost_eur", "clerk_hours", "wrong_docs", "silent_errors", "median_hours", "sla_miss"):
        for other in ("manual", "cloud_only", "onprem_only", "edge_only"):
            p[f"{m}_rel_vs_{other}"] = _ci([_rel(r["designs"][prim][m], r["designs"][other][m]) for r in runs])
    p["accuracy_vs_manual"] = _ci([r["designs"][prim]["field_accuracy"] - r["designs"][base]["field_accuracy"]
                                   for r in runs])
    for k in L["ablations"]:
        for m in ("cost_eur", "wrong_docs", "silent_errors", "sla_miss", "residency_violations", "clerk_hours"):
            p[f"{k}.{m}"] = _ci([r["designs"][k][m] - r["designs"][prim][m] for r in runs])
        p[f"{k}.cost_rel"] = _ci([_rel(r["designs"][k]["cost_eur"], r["designs"][prim]["cost_eur"]) for r in runs])
    models = {k: _ci([r["models"][k] for r in runs]) for k in runs[0]["models"]}
    reading = {}
    for q in runs[0]["reading"]:
        reading[q] = {k: _ci([r["reading"][q][k] for r in runs if q in r["reading"]]) for k in
                      runs[0]["reading"][q]}
    return {"split": split, "seeds": [r["seed"] for r in runs], "designs": D, "paired": p, "models": models,
            "reading": reading, "gate": runs[0]["gate"], "arrivals": _ci([r["arrivals"] for r in runs]),
            "types": list(TYPES)}


def sweep(split: str = "dev") -> list[dict]:
    """Volume sweep on the first two seeds: at what load does the on-prem server start to pay for itself?"""
    W0, T, L = world(), targets(), lab()
    gate, _ = gate_for()
    ds = designs(L)
    rows = []
    for factor in L["sweep"]["factors"]:
        W = world()
        for c in W["clients"]:
            c["docs_per_day"] = c["docs_per_day"] * factor
        per = {k: [] for k in L["sweep"]["designs"]}
        for seed in L["seeds"][split][: L["sweep"]["seeds"]]:
            pool = build(W0, split, seed)
            large, edge = train(W0, seed)
            annotate(pool, large, edge)
            arr = arrivals(W, split, seed, pool)
            for k in per:
                per[k].append(run(W, T, L, split, seed, pool, arr, gate, ds[k]))
        rows.append({"factor": factor, "docs_per_day": sum(c["docs_per_day"] for c in W["clients"]),
                     "designs": {k: {m: float(np.mean([o[m] for o in v])) for m in ("cost_per_1k", "sla_miss",
                                                                                   "wrong_doc_rate", "clerk_hours")}
                                 for k, v in per.items()}})
        print(f"[sweep] x{factor} " + " ".join(f"{k} €{v['cost_per_1k']:.0f}/1k miss {v['sla_miss']:.3f}"
                                               for k, v in rows[-1]["designs"].items()), file=sys.stderr)
    return rows


def run_split(split: str) -> dict:
    L = lab()
    out = aggregate(split, L, [run_seed(split, s) for s in L["seeds"][split]])
    if split == "dev":
        out["sweep"] = sweep(split)
    return out
