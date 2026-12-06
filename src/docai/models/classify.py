"""Document-type classifiers.

`Large` (character and word TF-IDF, logistic regression) runs on the on-prem server or in the cloud. `Edge` hashes
character n-grams into a fixed vector so it needs no vocabulary file, and is exported to ONNX and quantised to int8 for
the edge box; the same weights run under ONNX Runtime on x86 and on aarch64. Both are trained on generated text with
synthetic character noise and scored on real OCR output, so train/serve skew shows up in the numbers.
"""
from __future__ import annotations

import random
import tempfile
import time
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from onnx import TensorProto, helper, numpy_helper
from onnxruntime.quantization import QuantType, quantize_dynamic
from sklearn.feature_extraction.text import HashingVectorizer, TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union

from ..docs.generate import draw_doc, registry

N_HASH = 2 ** 14
_CONFUSE = {"0": "O", "O": "0", "1": "l", "l": "1", "5": "S", "8": "B", "e": "c", "a": "o", "m": "rn", "é": "e"}


def noisy(text: str, rate: float, r: random.Random) -> str:
    out = []
    for ch in text:
        x = r.random()
        if x < rate * 0.5 and ch in _CONFUSE:
            out.append(_CONFUSE[ch])
        elif x < rate * 0.7:
            continue
        elif x < rate:
            out.append(ch + r.choice(" .,'"))
        else:
            out.append(ch)
    return "".join(out)


def training_set(W: dict, n: int, seed: int) -> tuple[list[str], list[str]]:
    """Generated documents from every client, known template variants only, with 0-4% character noise."""
    r = random.Random(seed)
    orgs = registry()
    X, y = [], []
    for i in range(n):
        client = W["clients"][i % len(W["clients"])]
        d = draw_doc(r, f"t{i}", client, W, orgs, unseen_share=0.0)
        X.append(noisy("\n".join(d.lines), r.uniform(0, 0.04), r))
        y.append(d.type)
    return X, y


class Large:
    name = "tfidf_lr"

    def __init__(self, seed: int = 0):
        feats = make_union(TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True),
                           TfidfVectorizer(analyzer="word", ngram_range=(1, 2), min_df=2, sublinear_tf=True))
        self.pipe = make_pipeline(feats, LogisticRegression(C=8, max_iter=2000, random_state=seed))

    def fit(self, X, y):
        self.pipe.fit(X, y)
        self.classes = list(self.pipe.classes_)
        return self

    def proba(self, X) -> np.ndarray:
        return self.pipe.predict_proba(X)


class Edge:
    """Hashed character n-grams -> linear layer -> softmax, as an ONNX graph; int8 weights when quantised."""

    def __init__(self, seed: int = 0):
        self.vec = HashingVectorizer(analyzer="char_wb", ngram_range=(3, 5), n_features=N_HASH, alternate_sign=False,
                                     norm="l2")
        self.lr = LogisticRegression(C=20, max_iter=3000, random_state=seed)
        self.sessions: dict[str, ort.InferenceSession] = {}
        self.sizes: dict[str, int] = {}

    def fit(self, X, y):
        self.lr.fit(self.vec.transform(X), y)
        self.classes = list(self.lr.classes_)
        self._export()
        return self

    def features(self, X) -> np.ndarray:
        return self.vec.transform(X).toarray().astype(np.float32)

    def _export(self):
        W = self.lr.coef_.T.astype(np.float32)
        b = self.lr.intercept_.astype(np.float32)
        graph = helper.make_graph(
            [helper.make_node("MatMul", ["x", "W"], ["z"]), helper.make_node("Add", ["z", "b"], ["logits"]),
             helper.make_node("Softmax", ["logits"], ["p"], axis=1)],
            "doc_type", [helper.make_tensor_value_info("x", TensorProto.FLOAT, [None, N_HASH])],
            [helper.make_tensor_value_info("p", TensorProto.FLOAT, [None, len(self.classes)])],
            [numpy_helper.from_array(W, "W"), numpy_helper.from_array(b, "b")])
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)])
        model.ir_version = 8
        with tempfile.TemporaryDirectory() as tmp:
            fp32, int8 = Path(tmp) / "fp32.onnx", Path(tmp) / "int8.onnx"
            onnx.save(model, fp32)
            quantize_dynamic(str(fp32), str(int8), weight_type=QuantType.QInt8)
            for k, p in (("fp32", fp32), ("int8", int8)):
                self.sizes[k] = p.stat().st_size
                self.sessions[k] = ort.InferenceSession(p.read_bytes(), providers=["CPUExecutionProvider"])
            self.onnx_bytes = {"fp32": fp32.read_bytes(), "int8": int8.read_bytes()}

    def proba(self, X, precision: str = "int8") -> np.ndarray:
        return self.sessions[precision].run(["p"], {"x": self.features(X)})[0]

    def latency_ms(self, X, precision: str = "int8", reps: int = 3) -> float:
        f = self.features(X)
        s = self.sessions[precision]
        s.run(["p"], {"x": f[:1]})
        t = time.perf_counter()
        for _ in range(reps):
            for i in range(len(f)):
                s.run(["p"], {"x": f[i:i + 1]})
        return 1000 * (time.perf_counter() - t) / (reps * len(f))


def train(W: dict, seed: int, n: int = 2400) -> tuple[Large, Edge]:
    X, y = training_set(W, n, seed + 5000)
    return Large(seed).fit(X, y), Edge(seed).fit(X, y)


def predict(model, X, **kw) -> tuple[list[str], np.ndarray]:
    P = model.proba(X, **kw)
    return [model.classes[i] for i in P.argmax(1)], P.max(1)

