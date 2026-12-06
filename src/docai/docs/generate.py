"""Multilingual public-sector documents with known truth.

Each document carries the fields an institution keys in by hand today (reference, document date, amount,
organisation) plus the things that make extraction hard in practice: a second date that is not the document date,
net/VAT/total lines on invoices, and label wording that differs between templates. Template variant 2 never appears
in development; the held-out seeds use it to stand for a client that changes its forms.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

LANGS = ("en", "fr", "de")
TYPES = ("grant_application", "invoice", "reimbursement_claim", "complaint", "contract_amendment", "meeting_minutes")
FIELDS = ("reference", "date", "amount", "organisation")
HAS_AMOUNT = {"grant_application", "invoice", "reimbursement_claim", "contract_amendment"}

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
           "November", "December"],
    "fr": ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
           "novembre", "décembre"],
    "de": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober",
           "November", "Dezember"],
}

TITLES = {
    "grant_application": {"en": "Grant application", "fr": "Demande de subvention", "de": "Förderantrag"},
    "invoice": {"en": "Invoice", "fr": "Facture", "de": "Rechnung"},
    "reimbursement_claim": {"en": "Mission expense claim", "fr": "Demande de remboursement de frais de mission",
                            "de": "Antrag auf Erstattung von Dienstreisekosten"},
    "complaint": {"en": "Complaint", "fr": "Réclamation", "de": "Beschwerde"},
    "contract_amendment": {"en": "Contract amendment", "fr": "Avenant au contrat", "de": "Vertragsänderung"},
    "meeting_minutes": {"en": "Minutes of meeting", "fr": "Procès-verbal de réunion", "de": "Sitzungsprotokoll"},
}

# Labels by field, language and template variant. Variants 0 and 1 are what the rules were written against.
LABELS = {
    "reference": {"en": ["Reference:", "Ref. no.:", "File:"], "fr": ["Référence :", "Réf. :", "Dossier :"],
                  "de": ["Aktenzeichen:", "Az.:", "Vorgang:"]},
    "date": {"en": ["Date:", "Dated:", "Issued on"], "fr": ["Date :", "En date du", "Émis le"],
             "de": ["Datum:", "Vom:", "Ausgestellt am"]},
    "amount": {"en": ["Amount:", "Total:", "Sum due"], "fr": ["Montant :", "Total :", "Somme due"],
               "de": ["Betrag:", "Gesamt:", "Zu zahlen"]},
    "organisation": {"en": ["Beneficiary:", "Organisation:", "Submitted by"],
                     "fr": ["Bénéficiaire :", "Organisme :", "Présenté par"],
                     "de": ["Begünstigter:", "Organisation:", "Eingereicht von"]},
    "other_date": {"en": ["Deadline:", "Due by:", "Respond before"], "fr": ["Date limite :", "Échéance :",
                   "Répondre avant le"], "de": ["Frist:", "Fällig am:", "Antwort bis"]},
    "net": {"en": ["Net:", "Net amount:", "Subtotal"], "fr": ["HT :", "Montant HT :", "Sous-total"],
            "de": ["Netto:", "Nettobetrag:", "Zwischensumme"]},
    "vat": {"en": ["VAT:", "VAT 17%:", "Tax"], "fr": ["TVA :", "TVA 17 % :", "Taxe"],
            "de": ["MwSt.:", "MwSt. 17 %:", "Steuer"]},
}

FILLER = {
    "en": ["The request was received by the office and registered for processing.",
           "Supporting documents are attached in the annex.",
           "Please quote the reference above in all correspondence.",
           "The undersigned confirms that the information given is correct."],
    "fr": ["La demande a été reçue par le service et enregistrée pour traitement.",
           "Les pièces justificatives figurent en annexe.",
           "Veuillez rappeler la référence ci-dessus dans toute correspondance.",
           "Le soussigné certifie l'exactitude des informations fournies."],
    "de": ["Der Antrag ist bei der Stelle eingegangen und wurde zur Bearbeitung erfasst.",
           "Die Nachweise sind als Anlage beigefügt.",
           "Bitte geben Sie das obige Aktenzeichen bei jeder Korrespondenz an.",
           "Der Unterzeichnende bestätigt die Richtigkeit der Angaben."],
}

_STEMS = ["Nordwind", "Lumière", "Baltic", "Alpen", "Meridian", "Danube", "Atlas", "Helios", "Kestrel", "Vltava",
          "Riviera", "Ardennes", "Moselle", "Tagus", "Fjord", "Carpathia", "Sirius", "Oriel", "Linden", "Garonne"]
_KINDS = ["Solar", "Data", "Health", "Logistics", "Research", "Water", "Mobility", "Learning", "Heritage", "Grid"]
_FORMS = ["GmbH", "SARL", "S.A.", "BV", "Ltd", "ASBL", "e.V.", "SpA", "Oy", "AB"]


def registry(n: int = 80, seed: int = 11) -> list[str]:
    """The organisations an institution already knows (its supplier and beneficiary register)."""
    r = random.Random(seed)
    out: set[str] = set()
    while len(out) < n:
        out.add(f"{r.choice(_STEMS)} {r.choice(_KINDS)} {r.choice(_FORMS)}")
    return sorted(out)


def check_digit(digits: str) -> int:
    """Luhn check digit over the reference's digits; a misread digit almost always breaks it."""
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10


def make_reference(prefix: str, year: int, n: int) -> str:
    body = f"{year}{n:05d}"
    return f"{prefix}-{year}-{n:05d}-{check_digit(body)}"


def fmt_date(lang: str, y: int, m: int, d: int, style: int) -> str:
    if style == 0:
        return {"en": f"{d} {MONTHS['en'][m - 1]} {y}", "fr": f"{d} {MONTHS['fr'][m - 1]} {y}",
                "de": f"{d}. {MONTHS['de'][m - 1]} {y}"}[lang]
    return {"en": f"{d:02d}/{m:02d}/{y}", "fr": f"{d:02d}/{m:02d}/{y}", "de": f"{d:02d}.{m:02d}.{y}"}[lang]


def fmt_amount(lang: str, cents: int) -> str:
    whole, c = divmod(cents, 100)
    g = f"{whole:,}"
    if lang == "en":
        return f"EUR {g}.{c:02d}"
    if lang == "fr":
        return f"{g.replace(',', ' ')},{c:02d} €"
    return f"{g.replace(',', '.')},{c:02d} EUR"


@dataclass
class Doc:
    id: str
    client: str
    type: str
    lang: str
    variant: int
    sensitivity: str
    sla: str
    pages: int
    quality: str
    truth: dict
    lines: list[str] = field(default_factory=list)


def compose(r: random.Random, did: str, client: dict, dtype: str, lang: str, variant: int, orgs: list[str]) -> tuple:
    """Returns (truth, lines) for one document."""
    year = 2026
    ref = make_reference(client["prefix"], year, r.randrange(1, 99999))
    m, d = r.randint(1, 12), r.randint(1, 28)
    m2, d2 = r.randint(1, 12), r.randint(1, 28)
    while (m2, d2) == (m, d):
        m2, d2 = r.randint(1, 12), r.randint(1, 28)
    style = r.randint(0, 1)
    org = r.choice(orgs)
    truth = {"reference": ref, "date": f"{year}-{m:02d}-{d:02d}", "organisation": org, "amount": None,
             "other_date": f"{year}-{m2:02d}-{d2:02d}"}
    L = {k: v[lang][variant] for k, v in LABELS.items()}

    def lab(key: str, value: str) -> str:
        return f"{L[key]} {value}" if variant < 2 else f"{L[key]} — {value}"

    lines = [client["name"][lang], TITLES[dtype][lang], ""]
    head = [lab("reference", ref), lab("date", fmt_date(lang, year, m, d, style)), lab("organisation", org)]
    if variant == 1:
        head = [head[1], head[0], head[2]]
    if variant == 2:
        head = [head[2], head[0], head[1]]
    lines += head
    if dtype in HAS_AMOUNT:
        total = r.randrange(5_000, 2_500_000) if dtype != "reimbursement_claim" else r.randrange(2_000, 300_000)
        truth["amount"] = total
        if dtype == "invoice":
            net = round(total / 1.17)
            truth["net"] = net
            lines += [lab("net", fmt_amount(lang, net)), lab("vat", fmt_amount(lang, total - net)),
                      lab("amount", fmt_amount(lang, total))]
        else:
            lines.append(lab("amount", fmt_amount(lang, total)))
    lines.append(lab("other_date", fmt_date(lang, year, m2, d2, style)))
    lines.append("")
    lines += r.sample(FILLER[lang], k=3)
    return truth, lines


def draw_doc(r: random.Random, did: str, client: dict, W: dict, orgs: list[str], unseen_share: float) -> Doc:
    mix = client["types"]
    dtype = r.choices(list(mix), weights=list(mix.values()))[0]
    lang = r.choices(list(client["langs"]), weights=list(client["langs"].values()))[0]
    variant = 2 if r.random() < unseen_share else r.randint(0, 1)
    sens_w = client["sensitivity"].get(dtype, client["sensitivity"]["default"])
    sensitivity = r.choices(["public", "internal", "restricted"], weights=sens_w)[0]
    sla = r.choices(list(W["sla_mix"]), weights=list(W["sla_mix"].values()))[0]
    q = W["quality_mix"]
    quality = r.choices(list(q), weights=list(q.values()))[0]
    pages = r.choice(W["pages"][dtype])
    truth, lines = compose(r, did, client, dtype, lang, variant, orgs)
    return Doc(did, client["id"], dtype, lang, variant, sensitivity, sla, pages, quality, truth, lines)
