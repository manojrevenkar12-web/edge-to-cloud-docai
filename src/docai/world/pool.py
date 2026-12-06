"""The documents of one seed: generated, rendered, degraded, OCR'd by Tesseract and read by the rules.

OCR is the slow part (about half a second a page on a laptop core), so each seed renders a pool of distinct
documents once and caches the result under artifacts/. The quarter then replays arrivals over this pool. The
cache key covers the world settings and the code that produces the pool, so a change re-renders it.
"""
from __future__ import annotations

import hashlib
import json
import random
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path

from ..docs.generate import Doc, draw_doc, registry
from ..docs.render import render
from ..extract.rules import extract
from ..ocr.tesseract import cer, ocr
from ..paths import ARTIFACTS

_CODE = [Path(__file__).parents[1] / p for p in ("docs/generate.py", "docs/render.py", "ocr/tesseract.py",
                                                 "extract/rules.py", "world/pool.py")]


def clients_for(W: dict, split: str) -> list[dict]:
    """Applies the split's standing shocks (new forms, language shifts) to the client settings."""
    out = []
    for c in W["clients"]:
        c = dict(c)
        c["unseen_share"] = W["unseen_share"]
        for s in W["shocks"].get(split, []):
            if s.get("client") != c["id"]:
                continue
            if s["kind"] == "new_forms":
                c["unseen_share"] = s["share"]
            if s["kind"] == "language":
                c["langs"] = s["langs"]
        out.append(c)
    return out


def _key(W: dict, split: str, seed: int, n: int) -> str:
    h = hashlib.sha256(json.dumps([W["clients"], W["quality_mix"], W["sla_mix"], W["pages"], W["shocks"], W[
        "unseen_share"], split, seed, n], sort_keys=True).encode())
    for p in _CODE:
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def _read(doc: Doc, seed: int) -> dict:
    truth_text = "\n".join(doc.lines)
    if doc.quality == "digital":
        text, conf = truth_text, 99.0
        line_conf = [99.0] * len(text.splitlines())
    else:
        text, conf, line_conf = ocr(render(doc.lines, doc.quality, seed))
    rec = asdict(doc)
    rules = extract(text, registry())
    src = rules.pop("_src")
    rec |= {"text": text, "ocr_conf": conf, "cer": cer(truth_text, text), "rules": rules,
            "field_conf": {f: line_conf[i] for f, i in src.items()}}
    return rec


def draw_docs(W: dict, split: str, seed: int, n: int) -> list[Doc]:
    r = random.Random(seed * 1009 + 17)
    clients = clients_for(W, split)
    weights = [c["docs_per_day"] for c in clients]
    orgs = registry()
    docs = []
    for i in range(n):
        c = r.choices(clients, weights=weights)[0]
        docs.append(draw_doc(r, f"{split}-{seed}-{i:04d}", c, W, orgs, c["unseen_share"]))
    return docs


def build(W: dict, split: str, seed: int, n: int | None = None, workers: int = 2) -> list[dict]:
    n = n or W["pool_per_seed"]
    path = ARTIFACTS / "pool" / f"{split}-{seed}-{_key(W, split, seed, n)}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    docs = draw_docs(W, split, seed, n)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        pool = list(ex.map(_read, docs, [seed * 100003 + i for i in range(len(docs))], chunksize=8))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pool, ensure_ascii=False), encoding="utf-8")
    return pool
