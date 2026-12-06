"""Azure Functions (Python v2 model): Event Grid BlobCreated -> the shared pipeline."""
import json
import logging

import azure.functions as func
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobClient

from docai.adapters.eventgrid import handle
from docai.pipeline import Pipeline

app = func.FunctionApp()
_pipeline = Pipeline()
_cred = DefaultAzureCredential()   # managed identity; no keys in settings


def _fetch(url: str) -> bytes:
    return BlobClient.from_blob_url(url, credential=_cred).download_blob().readall()


@app.event_grid_trigger(arg_name="event")
def on_document(event: func.EventGridEvent) -> None:
    payload = {"eventType": event.event_type, "subject": event.subject, "data": event.get_json()}
    out = handle(payload, _fetch, _pipeline)
    level = logging.WARNING if out["action"] == "refused" else logging.INFO
    logging.log(level, json.dumps({k: v for k, v in out.items() if k != "result"} | {
        "decision": out.get("result", {}).get("decision")}))
