"""HTTP contract shared by every target: the same request and response on Azure Functions, the on-prem server and
the edge box."""
from __future__ import annotations

from functools import lru_cache
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from ..pipeline import Pipeline

app = FastAPI(title="edge-to-cloud-docai", version="0.1.0")


class DocumentIn(BaseModel):
    text: str | None = Field(None, description="Text layer of a digital document")
    image_base64: str | None = Field(None, description="A scanned page (PNG or JPEG), base64")
    sensitivity: Literal["public", "internal", "restricted"] = "internal"
    sla: Literal["interactive", "standard", "batch"] = "standard"

    @model_validator(mode="after")
    def one_source(self):
        if bool(self.text) == bool(self.image_base64):
            raise ValueError("send exactly one of text or image_base64")
        return self


@lru_cache(maxsize=1)
def pipeline() -> Pipeline:
    return Pipeline()


@app.get("/v1/health")
def health() -> dict:
    p = pipeline()
    return {"status": "ok", "classes": p.classes, "gate": p.gate}


@app.get("/v1/targets")
def target_list() -> dict:
    return {k: {"allowed": v["allowed"], "model": v.get("llm")} for k, v in pipeline().T.items()}


@app.post("/v1/documents")
def process(doc: DocumentIn) -> dict:
    try:
        return pipeline().process(text=doc.text, image_b64=doc.image_base64, sensitivity=doc.sensitivity,
                                  sla=doc.sla)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
