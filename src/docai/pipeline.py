"""The service's real pipeline, the same on every target: OCR, int8 classifier, rules, validators, gate, route.

Model extraction is not run here (no model weights ship with the repo): when the gate does not pass, the result
names the target the document must go to and why, which is what the Azure function and the on-prem and edge
workers use to hand it on.
"""
from __future__ import annotations

import base64
import io
import json

import numpy as np
import onnxruntime as ort
from PIL import Image
from sklearn.feature_extraction.text import HashingVectorizer

from .config import targets, world
from .docs.generate import registry
from .extract.rules import extract, required_fields, validate
from .models.classify import N_HASH, Edge, training_set
from .ocr.tesseract import ocr
from .paths import ROOT

MODELS = ROOT / "models"
DEFAULT_GATE = {"cls": 0.5, "ocr": 30.0}


def export() -> dict:
    """Trains the edge classifier on generated text and writes the int8 ONNX model and its settings."""
    X, y = training_set(world(), 2400, 5000)
    e = Edge(0).fit(X, y)
    MODELS.mkdir(exist_ok=True)
    (MODELS / "doc_type.int8.onnx").write_bytes(e.onnx_bytes["int8"])
    gate = DEFAULT_GATE
    try:  # the calibrated gate, if the calibration pool has been built
        from .lab.study import gate_for
        g, _ = gate_for()
        gate = {"cls": g.cls, "ocr": g.ocr}
    except Exception:  # noqa: BLE001 - export still works without OCR artifacts
        pass
    meta = {"classes": [str(c) for c in e.classes], "n_features": N_HASH, "analyzer": "char_wb",
            "ngram_range": [3, 5], "gate": gate, "bytes": e.sizes}
    (MODELS / "doc_type.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


class Pipeline:
    def __init__(self):
        meta = json.loads((MODELS / "doc_type.json").read_text(encoding="utf-8"))
        self.classes, self.gate = meta["classes"], meta["gate"]
        self.vec = HashingVectorizer(analyzer=meta["analyzer"], ngram_range=tuple(meta["ngram_range"]),
                                     n_features=meta["n_features"], alternate_sign=False, norm="l2")
        self.session = ort.InferenceSession(str(MODELS / "doc_type.int8.onnx"), providers=["CPUExecutionProvider"])
        self.register = registry()
        self.T = targets()

    def classify(self, text: str) -> tuple[str, float]:
        x = self.vec.transform([text]).toarray().astype(np.float32)
        p = self.session.run(["p"], {"x": x})[0][0]
        return self.classes[int(p.argmax())], float(p.max())

    def read(self, text: str | None = None, image_b64: str | None = None) -> tuple[str, list[float]]:
        if image_b64:
            img = Image.open(io.BytesIO(base64.b64decode(image_b64))).convert("L")
            text, _, line_conf = ocr(img)
            return text, line_conf
        text = text or ""
        return text, [99.0] * len(text.splitlines())

    def allowed(self, sensitivity: str) -> list[str]:
        return [k for k, v in self.T.items() if sensitivity in v["allowed"]]

    def route(self, sensitivity: str, sla: str, onprem_up: bool = True) -> dict:
        allowed = self.allowed(sensitivity)
        if "azure_functions" in allowed and (sla == "interactive" or not onprem_up):
            return {"target": "azure_functions", "reason": "allowed in the EU cloud region and needs to be fast"
                    if sla == "interactive" else "on-prem server unavailable"}
        if onprem_up:
            return {"target": "onprem_gpu", "reason": "restricted: stays on premises" if sensitivity == "restricted"
                    else "on-prem capacity is already paid for"}
        return {"target": "edge_jetson", "reason": "restricted and the on-prem server is down: small model on the "
                "office edge box, then review"}

    def process(self, *, text: str | None = None, image_b64: str | None = None, sensitivity: str = "internal",
                sla: str = "standard", onprem_up: bool = True) -> dict:
        if sensitivity not in ("public", "internal", "restricted"):
            raise ValueError("sensitivity must be public, internal or restricted")
        text, line_conf = self.read(text, image_b64)
        dtype, p = self.classify(text)
        values = extract(text, self.register)
        src = values.pop("_src")
        verdict = validate(values, dtype, self.register)
        req = required_fields(dtype)
        confs = [line_conf[src[f]] for f in req if f in src and src[f] < len(line_conf)]
        field_conf = min(confs) if confs else 0.0
        passes = verdict.clean and p >= self.gate["cls"] and field_conf >= self.gate["ocr"]
        fields = {f: values.get(f) for f in req}
        return {"type": dtype, "type_confidence": round(p, 4), "fields": fields, "validation": verdict.status,
                "field_ocr_confidence": round(field_conf, 1), "gate": {"passed": passes, **self.gate},
                "decision": {"target": "done_on_edge", "reason": "rules found every field and validators passed"}
                if passes else self.route(sensitivity, sla, onprem_up), "allowed_targets": self.allowed(sensitivity)}
