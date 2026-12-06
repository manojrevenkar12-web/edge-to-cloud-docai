"""Azure Event Grid adapter: a BlobCreated event becomes one pipeline call.

The inbox containers are named by sensitivity (inbox-public, inbox-internal). There is deliberately no restricted
container in the cloud; an event that names one is refused and reported, never processed.
"""
from __future__ import annotations

import base64
import re
from collections.abc import Callable

SUBJECT = re.compile(r"/blobServices/default/containers/inbox-(?P<sens>[a-z]+)/blobs/(?P<path>.+)$")
SLA = {"urgent": "interactive", "batch": "batch"}


def handle(event: dict, fetch: Callable[[str], bytes], pipeline) -> dict:
    if event.get("eventType") != "Microsoft.Storage.BlobCreated":
        return {"action": "ignored", "reason": f"event type {event.get('eventType')}"}
    m = SUBJECT.search(event.get("subject", ""))
    if not m:
        return {"action": "ignored", "reason": "not an inbox blob"}
    sens = m.group("sens")
    if sens not in ("public", "internal"):
        return {"action": "refused", "reason": f"'{sens}' documents may not be processed in the cloud",
                "alert": "residency"}
    path = m.group("path")
    sla = next((v for k, v in SLA.items() if f"/{k}/" in f"/{path}"), "standard")
    data = fetch(event["data"]["url"])
    is_text = path.endswith(".txt")
    result = pipeline.process(text=data.decode("utf-8") if is_text else None,
                              image_b64=None if is_text else base64.b64encode(data).decode(),
                              sensitivity=sens, sla=sla, onprem_up=True)
    return {"action": "processed", "blob": path, "result": result}
