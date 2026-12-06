"""Simulated LLM extraction (no model runs here).

A field is right with probability base * exp(-cer_k * CER) * (1 - penalty on unseen forms), where CER is the real
character error rate Tesseract produced on that page. A wrong field is a concrete wrong value of the kind models
actually return: the other date on the page, the net instead of the total, a slipped digit, a misspelt name. The
real validators then judge those values, so what gets caught and what slips through is decided by code, not by a
rate in a config file.
"""
from __future__ import annotations

import math
import random


def _slip_digit(ref: str, r: random.Random) -> str:
    chars = list(ref)
    idx = [i for i, ch in enumerate(chars) if ch.isdigit()]
    i = r.choice(idx)
    chars[i] = str((int(chars[i]) + r.randint(1, 9)) % 10)
    return "".join(chars)


def _misspell(name: str, r: random.Random) -> str:
    i = r.randrange(1, len(name) - 1)
    return name[:i] + r.choice("aeiourn") + name[i + 1:]


def p_correct(cfg: dict, cer: float, variant: int) -> float:
    return cfg["base"] * math.exp(-cfg["cer_k"] * cer) * (1 - (cfg["unseen_penalty"] if variant == 2 else 0.0))


def extract(doc: dict, cfg: dict, r: random.Random) -> dict:
    t = doc["truth"]
    p = p_correct(cfg, doc["cer"], doc["variant"])
    out = {"reference": t["reference"], "date": t["date"], "amount": t["amount"], "organisation": t["organisation"],
           "net": t.get("net"), "vat": (t["amount"] - t["net"]) if t.get("net") is not None else None}
    if r.random() > p:
        out["reference"] = _slip_digit(t["reference"], r)
    if r.random() > p:
        out["date"] = t["other_date"]
    if t["amount"] is not None and r.random() > p:
        out["amount"] = t["net"] if t.get("net") is not None else t["amount"] * 10
    if r.random() > p:
        out["organisation"] = _misspell(t["organisation"], r)
    return out


def tokens(doc: dict, W: dict, tier: str) -> tuple[int, int]:
    return doc["pages"] * W["llm"]["tokens_per_page"], W["llm"][tier]["tokens_out"]

