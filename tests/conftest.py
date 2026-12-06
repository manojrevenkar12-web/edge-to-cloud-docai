import random
from dataclasses import asdict

import pytest

from docai.config import lab, targets, world
from docai.docs.generate import draw_doc, registry
from docai.extract.rules import extract


@pytest.fixture(scope="session")
def W():
    return world()


@pytest.fixture(scope="session")
def T():
    return targets()


@pytest.fixture(scope="session")
def L():
    return lab()


def digital_pool(W, n=120, seed=3, unseen=0.0):
    """A pool without OCR (digital text layers only), for fast tests of the routing and the simulation."""
    r = random.Random(seed)
    orgs = registry()
    out = []
    for i in range(n):
        c = W["clients"][i % len(W["clients"])]
        d = draw_doc(r, f"t{i}", c, W, orgs, unseen)
        d.quality = "digital"
        text = "\n".join(d.lines)
        rules = extract(text, orgs)
        src = rules.pop("_src")
        rec = asdict(d) | {"text": text, "ocr_conf": 99.0, "cer": 0.0, "rules": rules,
                           "field_conf": {f: 99.0 for f in src}}
        rec |= {"pred_large": d.type, "pred_edge": d.type, "p_edge": 0.99, "rules_pred": d.type}
        out.append(rec)
    return out


@pytest.fixture(scope="session")
def pool(W):
    return digital_pool(W)
