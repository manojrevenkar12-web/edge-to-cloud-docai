"""Tesseract OCR with word confidences, and character error rate against the true text."""
from __future__ import annotations

import csv
import io
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

LANGS = "eng+fra+deu"


def ocr(img: Image.Image, langs: str = LANGS) -> tuple[str, float, list[float]]:
    """Returns (text, mean word confidence 0-100, lowest word confidence on each line). Runs the tesseract binary;
    one page, block layout. The per-line minimum lets the gate judge the lines a value came from, not the page."""
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "page.png"
        img.save(p)
        out = subprocess.run(["tesseract", str(p), "stdout", "-l", langs, "--psm", "6", "tsv"],
                             capture_output=True, text=True, check=True, env={"OMP_THREAD_LIMIT": "1"}).stdout
    rows = list(csv.DictReader(io.StringIO(out), delimiter="\t", quoting=csv.QUOTE_NONE))
    lines: dict[tuple, list[str]] = {}
    line_min: dict[tuple, float] = {}
    confs = []
    for row in rows:
        txt = (row.get("text") or "").strip()
        if row.get("level") != "5" or not txt:
            continue
        key = (int(row["block_num"]), int(row["par_num"]), int(row["line_num"]))
        lines.setdefault(key, []).append(txt)
        c = float(row["conf"])
        if c >= 0:
            confs.append(c)
            line_min[key] = min(line_min.get(key, 100.0), c)
    keys = sorted(lines)
    text = "\n".join(" ".join(lines[k]) for k in keys)
    return text, (sum(confs) / len(confs) if confs else 0.0), [line_min.get(k, 0.0) for k in keys]


def cer(ref: str, hyp: str) -> float:
    """Character error rate (Levenshtein distance / reference length), whitespace normalised."""
    a, b = " ".join(ref.split()), " ".join(hyp.split())
    if not a:
        return 0.0 if not b else 1.0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        prev = cur
    return prev[-1] / len(a)
