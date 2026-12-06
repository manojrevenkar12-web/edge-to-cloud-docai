import base64
import io

from fastapi.testclient import TestClient

from docai.adapters.eventgrid import handle
from docai.service.app import app, pipeline

INVOICE = ("Office central des achats\nFacture\n\nRéf. : PRC-2026-33995-8\nDate : 08/09/2026\n"
           "Organisme : Riviera Health SARL\nMontant HT : 19 746,32 €\nTVA : 3 356,88 €\nMontant : 23 103,20 €")


def test_health_and_targets():
    c = TestClient(app)
    assert c.get("/v1/health").json()["status"] == "ok"
    assert "restricted" not in c.get("/v1/targets").json()["azure_functions"]["allowed"]


def test_clean_invoice_finishes_on_the_edge():
    r = TestClient(app).post("/v1/documents", json={"text": INVOICE, "sensitivity": "internal"}).json()
    assert r["type"] == "invoice" and r["decision"]["target"] == "done_on_edge"
    assert r["fields"]["amount"] == 2310320


def test_restricted_new_form_stays_on_premises():
    text = INVOICE.replace("Date : 08/09/2026", "Émis le — 08/09/2026")
    r = TestClient(app).post("/v1/documents", json={"text": text, "sensitivity": "restricted"}).json()
    assert r["decision"]["target"] == "onprem_gpu" and "azure_functions" not in r["allowed_targets"]


def test_one_source_only():
    assert TestClient(app).post("/v1/documents", json={"text": "x", "image_base64": "eA=="}).status_code == 422


def test_event_grid_refuses_restricted_and_processes_public():
    ev = {"eventType": "Microsoft.Storage.BlobCreated", "data": {"url": "https://x/blob"},
          "subject": "/blobServices/default/containers/inbox-restricted/blobs/staff/a.png"}
    assert handle(ev, lambda u: b"", pipeline())["action"] == "refused"
    ev["subject"] = "/blobServices/default/containers/inbox-public/blobs/procurement/urgent/a.txt"
    out = handle(ev, lambda u: INVOICE.encode(), pipeline())
    assert out["action"] == "processed" and out["result"]["type"] == "invoice"


def test_scanned_page_goes_through_ocr(W):
    from docai.docs.render import render
    img = render(INVOICE.splitlines(), "clean_scan", 3)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    r = TestClient(app).post("/v1/documents", json={"image_base64": base64.b64encode(buf.getvalue()).decode()}).json()
    assert r["type"] == "invoice" and r["fields"]["reference"] == "PRC-2026-33995-8"
