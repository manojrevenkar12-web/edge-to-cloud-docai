"""The edge gate: when a document can be finished on the edge box without a model call or a person.

A document passes when the rules found every field its predicted type needs, no validator failed, the int8
classifier is confident and OCR confidence is high enough. The two thresholds are set on a past quarter's documents
(the calibration pool) as the most permissive pair whose accepted documents carry a wrong field at most
`target_silent_error` of the time. Nothing from the quarter being scored is used.
"""
from __future__ import annotations

from dataclasses import dataclass

from ..docs.generate import registry
from ..extract.rules import correct, required_fields, validate


@dataclass(frozen=True)
class Gate:
    cls: float
    ocr: float

    def passes(self, rec: dict, use_validation: bool = True) -> bool:
        ok = validate(rec["rules"], rec["pred_edge"], registry()).clean if use_validation else True
        return ok and rec["p_edge"] >= self.cls and field_conf(rec) >= self.ocr


def field_conf(rec: dict) -> float:
    """Lowest OCR word confidence on the lines the required values were read from."""
    req = required_fields(rec["pred_edge"])
    vals = [rec["field_conf"][f] for f in req if f in rec["field_conf"]]
    return min(vals) if vals else 0.0


def calibrate(pool: list[dict], grid: dict, target: float, min_accept: int = 20) -> tuple[Gate, dict]:
    best, best_stats = Gate(1.01, 101), {"accept": 0.0, "silent": 0.0}
    for c in grid["cls"]:
        for o in grid["ocr"]:
            g = Gate(c, o)
            acc = [d for d in pool if g.passes(d)]
            if len(acc) < min_accept:
                continue
            wrong = sum(not all(correct(d["rules"], d["truth"], d["type"]).values()) or d["pred_edge"] != d["type"]
                        for d in acc)
            silent, share = wrong / len(acc), len(acc) / len(pool)
            if silent <= target and share > best_stats["accept"]:
                best, best_stats = g, {"accept": share, "silent": silent}
    return best, best_stats
