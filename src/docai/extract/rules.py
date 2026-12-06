"""Rule-based extraction and the validators that decide whether a value can be trusted without a person.

The rules were written against template variants 0 and 1 only. They find the reference by its format, the
organisation by matching the institution's register, and the date and amount by their labels. A form with labels
they have never seen yields missing values, never guessed ones, so the router escalates it.
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass

from ..docs.generate import HAS_AMOUNT, LABELS, MONTHS, check_digit

KNOWN = (0, 1)
REF_RE = re.compile(r"\b([A-Z]{3})\s?-\s?(\d{4})\s?-\s?(\d{5})\s?-\s?(\d)\b")
_MONTHS = {m.lower(): i + 1 for lang in MONTHS.values() for i, m in enumerate(lang)}
_MONTHS |= {"fevrier": 2, "aout": 8, "decembre": 12, "marz": 3}
DATE_RES = [
    re.compile(r"\b(\d{1,2})[./](\d{1,2})[./](20\d\d)\b"),
    re.compile(r"\b(\d{1,2})\.?\s+([A-Za-zÀ-ÿ]+)\s+(20\d\d)\b"),
]
AMOUNT_RE = re.compile(r"(?:EUR|€)?\s*(\d{1,3}(?:[ ., ]\d{3})*[.,]\d{2})\s*(?:EUR|€)?")


def _label_res(key: str) -> list[re.Pattern]:
    labels = {LABELS[key][lang][v] for lang in LABELS[key] for v in KNOWN}
    out = []
    for lab in sorted(labels, key=len, reverse=True):
        word = re.escape(lab.rstrip(":").strip())
        sep = r"\s*:\s*" if lab.strip().endswith(":") else r"\s+"
        out.append(re.compile(r"^\W{0,3}" + word + sep + r"(.+)$", re.I))
    return out


LABEL_RES = {k: _label_res(k) for k in ("date", "amount", "organisation", "net", "vat")}


def parse_date(s: str) -> str | None:
    for i, rx in enumerate(DATE_RES):
        m = rx.search(s)
        if not m:
            continue
        if i == 0:
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            name = m.group(2).lower().replace("é", "e").replace("û", "u").replace("ä", "a")
            mo = _MONTHS.get(m.group(2).lower()) or _MONTHS.get(name)
            if mo is None:
                continue
            d, y = int(m.group(1)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y}-{mo:02d}-{d:02d}"
    return None


def parse_amount(s: str) -> int | None:
    m = AMOUNT_RE.search(s)
    if not m:
        return None
    raw = re.sub(r"[  ]", "", m.group(1))
    whole, cents = raw[:-3], raw[-2:]
    whole = re.sub(r"[.,]", "", whole)
    if not whole.isdigit():
        return None
    return int(whole) * 100 + int(cents)


def _by_label(lines: list[str], key: str) -> tuple[str | None, int | None]:
    for i, line in enumerate(lines):
        for rx in LABEL_RES[key]:
            m = rx.search(line.strip())
            if m:
                return m.group(1).strip(), i
    return None, None


def match_org(s: str, register: list[str], cutoff: float = 0.86) -> str | None:
    s = re.sub(r"\s+", " ", s.strip(" ‘'—-"))
    hit = difflib.get_close_matches(s, register, n=1, cutoff=cutoff)
    return hit[0] if hit else None


def extract(text: str, register: list[str]) -> dict:
    """Values by field, plus `_src`: the line each value was read from (for per-line OCR confidence)."""
    lines = text.splitlines()
    out: dict = {"reference": None, "date": None, "amount": None, "organisation": None, "net": None, "vat": None}
    src: dict = {}
    for i, line in enumerate(lines):
        m = REF_RE.search(line)
        if m:
            out["reference"], src["reference"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}-{m.group(4)}", i
            break
    v, i = _by_label(lines, "date")
    if v and parse_date(v):
        out["date"], src["date"] = parse_date(v), i
    for key in ("amount", "net", "vat"):
        v, i = _by_label(lines, key)
        if v and parse_amount(v) is not None:
            out[key] = parse_amount(v)
            if key == "amount":
                src["amount"] = i
    v, i = _by_label(lines, "organisation")
    if v and match_org(v, register):
        out["organisation"], src["organisation"] = match_org(v, register), i
    else:  # the register is known, so scan for it whatever the label says
        for i, line in enumerate(lines):
            hit = match_org(line.split(":")[-1].split("—")[-1], register, cutoff=0.9)
            if hit:
                out["organisation"], src["organisation"] = hit, i
                break
    out["_src"] = src
    return out


@dataclass
class Verdict:
    status: dict          # field -> ok | unverifiable | fail | missing
    required: tuple

    @property
    def clean(self) -> bool:
        return all(self.status[f] in ("ok", "unverifiable") for f in self.required)

    @property
    def n_ok(self) -> int:
        return sum(self.status[f] == "ok" for f in self.required)


def required_fields(dtype: str) -> tuple:
    return ("reference", "date", "amount", "organisation") if dtype in HAS_AMOUNT else ("reference", "date",
                                                                                        "organisation")


PREFIXES = {"GRA", "PRC", "HRS", "CIT"}


def validate(values: dict, dtype: str, register: list[str], prefixes: set[str] = PREFIXES) -> Verdict:
    req = required_fields(dtype)
    st: dict = {}
    ref = values.get("reference")
    if ref is None:
        st["reference"] = "missing"
    else:
        m = REF_RE.fullmatch(ref)
        ok = m and m.group(1) in prefixes and check_digit(m.group(2) + m.group(3)) == int(m.group(4))
        st["reference"] = "ok" if ok else "fail"
    d = values.get("date")
    st["date"] = "missing" if d is None else ("unverifiable" if d.startswith("2026-") else "fail")
    a = values.get("amount")
    if a is None:
        st["amount"] = "missing"
    elif dtype == "invoice" and values.get("net") is not None and values.get("vat") is not None:
        st["amount"] = "ok" if abs(values["net"] + values["vat"] - a) <= 1 else "fail"
    else:
        st["amount"] = "unverifiable" if a > 0 else "fail"
    o = values.get("organisation")
    st["organisation"] = "missing" if o is None else ("ok" if o in register else "fail")
    return Verdict(st, req)


def correct(values: dict, truth: dict, dtype: str) -> dict:
    """Which required fields match the truth (the answer key, never seen by the router)."""
    return {f: values.get(f) == truth.get(f) for f in required_fields(dtype)}
