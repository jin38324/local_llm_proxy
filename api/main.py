from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

from api.config import Settings, get_settings
from api.logging_store import JsonlLogStore
from api.proxy import forward_request


app = FastAPI(title="Local LLM Proxy", version="0.1.0")


@app.on_event("startup")
async def validate_config() -> None:
    settings = get_settings()
    app.state.settings = settings
    app.state.log_store = JsonlLogStore(settings.log_path)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/responses")
async def responses(request: Request) -> Response:
    return await _handle_proxy_request(request, endpoint="responses")


@app.post("/v1/chat/completions")
async def chat_completions(request: Request) -> Response:
    return await _handle_proxy_request(request, endpoint="chat/completions")

@app.get("/v1/models")
async def models(request: Request) -> Response:
    settings: Settings = request.app.state.settings
    data = []
    if settings.model_list:
        for model in settings.model_list:
            data.append({"id": model, "object": "model", "owned_by": "oci"})
    return Response(
        content=json.dumps({"data": data}),
        media_type="application/json",
    )


async def _handle_proxy_request(request: Request, *, endpoint: str) -> Response:
    settings: Settings = request.app.state.settings
    _authorize(request, settings)
    body = await _json_body(request)
    return await forward_request(
        request=request,
        endpoint=endpoint,
        body=body,
        settings=settings,
        log_store=request.app.state.log_store,
    )


def _authorize(request: Request, settings: Settings) -> None:
    if not settings.llm_api_key:        
        expected = f"Bearer {settings.local_proxy_token}"
        if request.headers.get("authorization") != expected:
            raise HTTPException(status_code=401, detail="Invalid local proxy token")


async def _json_body(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Malformed JSON request body") from exc

    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="JSON request body must be an object")
    return body
