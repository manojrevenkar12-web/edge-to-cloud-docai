"""A quarter of arrivals processed under one design.

Arrivals replay the seed's OCR'd pool. Every resource with a queue is booked in arrival order: OCR workers and
model slots on each edge box, OCR workers and model slots on the on-prem server, and clerks who only work office
hours. Azure Functions scale out, so they only add cold starts. Each arrival draws its luck from (seed, arrival)
so every design meets the same documents with the same luck.
"""
from __future__ import annotations

import heapq
import math
import random
import zlib

import numpy as np

from ..docs.generate import registry
from ..extract.rules import correct, required_fields, validate
from ..llm.tiers import extract as llm_extract
from ..route.gate import Gate

DAY = 86400


def _rng(*key) -> random.Random:
    return random.Random(zlib.crc32(repr(key).encode()))


class Pool:
    """n identical servers; book() returns (start, end) on the earliest free one."""

    def __init__(self, n: int, hours: tuple[int, int] | None = None):
        self.free = [0.0] * max(1, n)
        heapq.heapify(self.free)
        self.hours = hours

    def wait(self, ready: float) -> float:
        return max(0.0, self.free[0] - ready)

    def book(self, ready: float, dur: float) -> tuple[float, float]:
        t = max(ready, heapq.heappop(self.free))
        if self.hours:
            h0, h1 = self.hours[0] * 3600, self.hours[1] * 3600
            day, sec = divmod(t, DAY)
            if sec < h0:
                t = day * DAY + h0
            elif sec + dur > h1:
                t = (day + 1) * DAY + h0
        end = t + dur
        heapq.heappush(self.free, end)
        return t, end


def arrivals(W: dict, split: str, seed: int, pool: list[dict]) -> list[dict]:
    r = random.Random(seed * 31 + 7)
    rng = np.random.default_rng(seed)
    by_client: dict[str, list[int]] = {}
    for i, d in enumerate(pool):
        by_client.setdefault(d["client"], []).append(i)
    bursts = [s for s in W["shocks"].get(split, []) if s["kind"] == "burst"]
    h0, h1 = W["hours"]
    out = []
    for day in range(W["days"]):
        for c in W["clients"]:
            f = math.prod(s["factor"] for s in bursts if s["client"] == c["id"] and s["start"] <= day < s["start"]
                          + s["days"])
            for _ in range(rng.poisson(c["docs_per_day"] * f)):
                sec = r.uniform(0, 86400) if r.random() < 0.03 else r.uniform(h0 * 3600, (h1 - 0.5) * 3600)
                out.append({"t": day * DAY + sec, "doc": r.choice(by_client[c["id"]]), "client": c["id"]})
    out.sort(key=lambda a: a["t"])
    for k, a in enumerate(out):
        a["id"] = k
    return out


class Sim:
    def __init__(self, W: dict, T: dict, L: dict, split: str, seed: int, pool: list[dict], gate: Gate, design: dict):
        self.W, self.T, self.L, self.split, self.seed, self.pool, self.gate, self.d = W, T, L, split, seed, pool, \
            gate, design
        self.reg = registry()
        te, to = T["edge_jetson"], T["onprem_gpu"]
        self.edge_ocr = {c["id"]: Pool(te["ocr_workers"] * te["per_client"]) for c in W["clients"]}
        self.edge_slm = {c["id"]: Pool(te["slots"] * te["per_client"]) for c in W["clients"]}
        self.on_ocr, self.on_llm = Pool(to["ocr_workers"] * to["servers"]), Pool(to["slots"] * to["servers"])
        self.clerks = Pool(W["people"]["clerks"], tuple(W["hours"]))
        self.outages = [(s["start"] * DAY, (s["start"] + s["days"]) * DAY) for s in W["shocks"].get(split, [])
                        if s["kind"] == "outage" and s["target"] == "onprem_gpu"]
        self.m = {"docs": 0, "fields": 0, "fields_right": 0, "silent": 0, "auto": 0, "reviewed": 0, "keyed": 0,
                  "violations": 0, "cloud_eur": 0.0, "clerk_min": 0.0, "lat": [], "lat_by_sla": {}, "miss_by_sla": {},
                  "n_by_sla": {}, "by_target": {"edge": 0, "onprem": 0, "cloud": 0, "clerk": 0},
                  "unseen_docs": 0, "unseen_silent": 0, "restricted_docs": 0, "wrong": 0,
                  "auto_by": {"rules": 0, "edge": 0, "onprem": 0, "cloud": 0}}
        self.used = set()

    # ---- resources -------------------------------------------------------------------------------------------
    def _down(self, t: float) -> float | None:
        for a, b in self.outages:
            if a <= t < b:
                return b
        return None

    def _llm_seconds(self, doc: dict, target: str) -> float:
        cfg = self.T[target]
        tin = doc["pages"] * self.W["llm"]["tokens_per_page"]
        tout = self.W["llm"][cfg["llm"]]["tokens_out"]
        return cfg["llm_overhead_s"] + tin / cfg["tokens_in_per_s"] + tout / cfg["tokens_out_per_s"]

    def _ocr_seconds(self, doc: dict, target: str) -> float:
        return 0.0 if doc["quality"] == "digital" else doc["pages"] * self.T[target]["ocr_s_per_page"]

    def _cloud(self, doc: dict, t: float, r: random.Random, ocr: bool) -> float:
        cfg = self.T["azure_functions"]
        self.used.add("cloud")
        dur = (cfg["cold_start_s"] if r.random() < cfg["cold_start_p"] else 0.0) + self._llm_seconds(doc,
                                                                                                      "azure_functions")
        if ocr:
            dur += self._ocr_seconds(doc, "azure_functions")
        tin = doc["pages"] * self.W["llm"]["tokens_per_page"]
        tout = self.W["llm"]["llm_cloud"]["tokens_out"]
        self.m["cloud_eur"] += cfg["function_eur_per_doc"] + cfg["egress_eur_per_doc"] + tin / 1e6 * cfg[
            "price_in_per_mtok"] + tout / 1e6 * cfg["price_out_per_mtok"]
        self.m["by_target"]["cloud"] += 1
        return t + dur

    def _onprem(self, doc: dict, t: float, ocr: bool) -> float:
        self.used.add("onprem")
        back = self._down(t)
        if back is not None:
            t = back
        if ocr:
            _, t = self.on_ocr.book(t, self._ocr_seconds(doc, "onprem_gpu"))
        _, t = self.on_llm.book(t, self._llm_seconds(doc, "onprem_gpu"))
        self.m["by_target"]["onprem"] += 1
        return t

    def _edge_read(self, doc: dict, client: str, t: float) -> float:
        self.used.add("edge")
        if doc["quality"] != "digital":
            _, t = self.edge_ocr[client].book(t, self._ocr_seconds(doc, "edge_jetson"))
        return t + self.T["edge_jetson"]["classify_ms"] / 1000

    def _edge_slm(self, doc: dict, client: str, t: float) -> float:
        _, t = self.edge_slm[client].book(t, self._llm_seconds(doc, "edge_jetson"))
        self.m["by_target"]["edge"] += 1
        return t

    def _clerk(self, t: float, minutes: float) -> float:
        _, end = self.clerks.book(t, minutes * 60)
        self.m["clerk_min"] += minutes
        self.m["by_target"]["clerk"] += 1
        return end

    # ---- outputs ---------------------------------------------------------------------------------------------
    def _human(self, doc: dict, r: random.Random) -> dict:
        e = self.W["people"]["field_error"]
        t = doc["truth"]
        return {f: (t[f] if r.random() > e else "error") for f in ("reference", "date", "amount", "organisation")}

    def _keep(self, values: dict, pred: str) -> dict:
        keep = set(required_fields(pred))
        return {k: (v if k in keep else None) for k, v in values.items()}

    def _finish(self, a: dict, doc: dict, out: dict, t_end: float, auto: bool, where: str):
        right = correct(out, doc["truth"], doc["type"])
        n = len(right)
        self.m["docs"] += 1
        self.m["fields"] += n
        self.m["fields_right"] += sum(right.values())
        wrong = not all(right.values())
        self.m["wrong"] += wrong
        if auto:
            self.m["auto"] += 1
            self.m["silent"] += wrong
            self.m["auto_by"]["rules" if where == "rules" else where] += 1
        if doc["variant"] == 2:
            self.m["unseen_docs"] += 1
            self.m["unseen_silent"] += auto and wrong
        if doc["sensitivity"] == "restricted":
            self.m["restricted_docs"] += 1
            if where == "cloud":
                self.m["violations"] += 1
        lat = t_end - a["t"]
        sla = doc["sla"]
        self.m["lat"].append(lat)
        self.m["lat_by_sla"].setdefault(sla, []).append(lat)
        self.m["n_by_sla"][sla] = self.m["n_by_sla"].get(sla, 0) + 1
        self.m["miss_by_sla"][sla] = self.m["miss_by_sla"].get(sla, 0) + (lat > self.W["sla_seconds"][sla])

    # ---- one arrival -----------------------------------------------------------------------------------------
    def step(self, a: dict):
        doc, d, P = self.pool[a["doc"]], self.d, self.W["people"]
        r = _rng(self.split, self.seed, a["id"])
        t, client = a["t"], a["client"]
        allowed = lambda target: doc["sensitivity"] in self.T[target]["allowed"]  # noqa: E731

        if d["mode"] == "manual":
            self.m["keyed"] += 1
            return self._finish(a, doc, self._human(doc, r), self._clerk(t, P["key_minutes"]), False, "clerk")

        if d["mode"] == "single":
            tgt = d["target"]
            if not allowed(tgt):
                self.m["keyed"] += 1
                return self._finish(a, doc, self._human(doc, r), self._clerk(t, P["key_minutes"]), False, "clerk")
            tier = self.T[tgt]["llm"]
            end = self._cloud(doc, t, r, True) if tgt == "azure_functions" else self._onprem(doc, t, True)
            out = self._keep(llm_extract(doc, self.W["llm"][tier], r), doc["pred_large"])
            return self._after_model(a, doc, out, doc["pred_large"], end, r, "cloud" if tgt == "azure_functions"
                                     else "onprem")

        if d["mode"] == "edge_only":
            t = self._edge_read(doc, client, t)
            if self.gate.passes(doc):
                return self._finish(a, doc, self._keep(doc["rules"], doc["pred_edge"]), t, True, "rules")
            end = self._edge_slm(doc, client, t)
            out = self._keep(llm_extract(doc, self.W["llm"]["slm_edge"], r), doc["pred_edge"])
            return self._after_model(a, doc, out, doc["pred_edge"], end, r, "edge")

        # router
        ocr_done = False
        if d["gate"]:
            t = self._edge_read(doc, client, t)
            ocr_done = True
            if self.gate.passes(doc, d["validate"]):
                return self._finish(a, doc, self._keep(doc["rules"], doc["pred_edge"]), t, True, "rules")
        where = self._choose(doc, t, ocr_done)
        if where == "cloud":
            end, tier = self._cloud(doc, t, r, not ocr_done), "llm_cloud"
        elif where == "onprem":
            end, tier = self._onprem(doc, t, not ocr_done), "llm_onprem"
        else:
            if not ocr_done:
                t = self._edge_read(doc, client, t)
            end, tier = self._edge_slm(doc, client, t), "slm_edge"
        pred = doc["pred_edge"] if where == "edge" else doc["pred_large"]
        out = self._keep(llm_extract(doc, self.W["llm"][tier], r), pred)
        return self._after_model(a, doc, out, pred, end, r, where)

    def _choose(self, doc: dict, t: float, ocr_done: bool) -> str:
        d = self.d
        cloud_ok = (not d["residency"]) or doc["sensitivity"] in self.T["azure_functions"]["allowed"]
        down = self._down(t) is not None or not d.get("onprem", True)
        if not d["queue_aware"]:
            return "cloud" if cloud_ok else ("edge" if down else "onprem")
        if down:
            return "cloud" if cloud_ok else "edge"
        budget = self.W["sla_seconds"][doc["sla"]] * self.L["queue_budget"]
        est = self.on_llm.wait(t) + self._llm_seconds(doc, "onprem_gpu") + (
            0 if ocr_done else self.on_ocr.wait(t) + self._ocr_seconds(doc, "onprem_gpu"))
        if est <= budget or not cloud_ok:
            return "onprem"
        return "cloud"

    def _trusted(self, out: dict, doc: dict, pred: str) -> bool:
        """Validators must pass; with `agree`, every field must also match an independent read (the rules on the
        same page) or be proven by a validator (check digit, register, invoice arithmetic)."""
        v = validate(out, pred, self.reg)
        if not v.clean:
            return False
        if not self.d.get("agree", False):
            return True
        for f in required_fields(pred):
            mine = doc["rules"].get(f)
            if mine is not None and doc["rules_pred"] == pred:
                if mine != out.get(f):
                    return False
            elif v.status[f] != "ok":
                return False
        return True

    def _after_model(self, a: dict, doc: dict, out: dict, pred: str, end: float, r: random.Random, where: str):
        if not self.d.get("validate", True) or self._trusted(out, doc, pred):
            return self._finish(a, doc, out, end, True, where)
        self.m["reviewed"] += 1
        fixed = self._human(doc, r)
        return self._finish(a, doc, fixed, self._clerk(end, self.W["people"]["review_minutes"]), False, where)

    # ---- totals ----------------------------------------------------------------------------------------------
    def totals(self) -> dict:
        m, T, L = self.m, self.T, self.L
        fixed = 0.0
        if "onprem" in self.used:
            fixed += T["onprem_gpu"]["monthly_eur"] * T["onprem_gpu"]["servers"] * L["months"]
        if "edge" in self.used:
            fixed += T["edge_jetson"]["monthly_eur"] * T["edge_jetson"]["per_client"] * len(self.W["clients"]) * L[
                "months"]
        people = m["clerk_min"] / 60 * self.W["people"]["rate_eur_hour"]
        total = fixed + m["cloud_eur"] + people
        lat = np.asarray(m["lat"])
        inter = np.asarray(m["lat_by_sla"].get("interactive", [0.0]))
        n = max(m["docs"], 1)
        return {
            "docs": m["docs"], "field_accuracy": m["fields_right"] / max(m["fields"], 1),
            "silent_error_rate": m["silent"] / max(m["auto"], 1), "silent_errors": m["silent"],
            "straight_through": m["auto"] / n, "reviewed_share": m["reviewed"] / n, "keyed_share": m["keyed"] / n,
            "clerk_hours": m["clerk_min"] / 60, "residency_violations": m["violations"],
            "cost_eur": total, "cost_per_1k": total / n * 1000, "cloud_eur": m["cloud_eur"], "fixed_eur": fixed,
            "people_eur": people,
            "sla_miss": sum(m["miss_by_sla"].values()) / n,
            "sla_miss_interactive": m["miss_by_sla"].get("interactive", 0) / max(m["n_by_sla"].get("interactive",
                                                                                                    1), 1),
            "p95_interactive_s": float(np.percentile(inter, 95)), "median_hours": float(np.median(lat) / 3600),
            "share_edge": m["by_target"]["edge"] / n, "share_onprem": m["by_target"]["onprem"] / n,
            "share_cloud": m["by_target"]["cloud"] / n, "wrong_docs": m["wrong"], "wrong_doc_rate": m["wrong"] / n,
            "auto_rules": m["auto_by"]["rules"] / n, "auto_edge_model": m["auto_by"]["edge"] / n,
            "auto_onprem_model": m["auto_by"]["onprem"] / n, "auto_cloud_model": m["auto_by"]["cloud"] / n,
            "unseen_docs": m["unseen_docs"], "unseen_silent": m["unseen_silent"],
            "restricted_docs": m["restricted_docs"],
        }


def run(W: dict, T: dict, L: dict, split: str, seed: int, pool: list[dict], arr: list[dict], gate: Gate,
        design: dict) -> dict:
    s = Sim(W, T, L, split, seed, pool, gate, design)
    for a in arr:
        s.step(a)
    return s.totals()
