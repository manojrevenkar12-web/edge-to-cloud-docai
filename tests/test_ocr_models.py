import random

from docai.docs.generate import draw_doc, registry
from docai.docs.render import render
from docai.models.classify import Edge, noisy, training_set
from docai.ocr.tesseract import cer, ocr


def test_tesseract_reads_a_clean_page(W):
    d = draw_doc(random.Random(1), "o", W["clients"][1], W, registry(), 0.0)
    text, conf, line_conf = ocr(render(d.lines, "clean_scan", 1))
    assert cer("\n".join(d.lines), text) < 0.03
    assert conf > 80 and len(line_conf) == len(text.splitlines())


def test_int8_edge_model_is_smaller_and_as_accurate(W):
    X, y = training_set(W, 600, 1)
    e = Edge(0).fit(X, y)
    r = random.Random(2)
    Xt, yt = training_set(W, 200, 99)
    Xt = [noisy(x, 0.03, r) for x in Xt]
    acc = {p: sum(a == b for a, b in zip([e.classes[i] for i in e.proba(Xt, p).argmax(1)], yt, strict=True))
           / len(yt) for p in ("fp32", "int8")}
    assert e.sizes["int8"] * 3 < e.sizes["fp32"]
    assert acc["int8"] >= acc["fp32"] - 0.01 and acc["int8"] > 0.95
