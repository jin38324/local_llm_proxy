from __future__ import annotations

import time
import uuid
from typing import Any, AsyncIterator

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import Response, StreamingResponse

from api.config import Settings
from api.logging_store import JsonlLogStore

def _upstream_url(settings: Settings, endpoint: str) -> str:
    return f"{settings.llm_base_url}/{endpoint.lstrip('/')}"


def _upstream_headers(request: Request, settings: Settings) -> dict[str, str]:
    headers = {
        key: value
        for key, value in request.headers.items()
    }
    # 移除content-length，让httpx重新计算
    headers.pop("content-length", None)
    # 代理真实API Key
    if settings.llm_api_key:
        headers["authorization"] = f"Bearer {settings.llm_api_key}"
    return headers

def _expand_namespaces(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """展开 namespace 类型的工具，将其中的子工具添加到顶层"""
    expanded_tools = []
    for tool in tools:
        if tool.get("type") == "namespace":
            # 展开 namespace 中的 tools
            nested_tools = tool.get("tools", [])
            expanded_tools.extend(nested_tools)
        else:
            expanded_tools.append(tool)
    return expanded_tools


def _build_upstream_body(
    body: dict[str, Any], settings: Settings
) -> tuple[dict[str, Any], Any, str]:
    upstream_body = body.copy()
    if settings.oci_model_mapping:
        original_model = upstream_body.get("model")
        target_model = settings.oci_model_mapping.get(original_model, original_model)
        upstream_body["model"] = target_model

    if settings.enable_namespace_expansion:
        tools = upstream_body.get("tools", [])
        upstream_body["tools"] = _expand_namespaces(tools)

    if settings.enable_x_search:
        tools = upstream_body.get("tools", [])
        tools.append({"type": "x_search"})
        upstream_body["tools"] = tools
    return upstream_body

def _parse_response_body(response: httpx.Response) -> Any:
    content_type = response.headers.get("content-type", "")
    if "application/json" in content_type:
        try:
            return response.json()
        except ValueError:
            return response.text
    return response.text


async def forward_request(
    *,
    request: Request,
    endpoint: str,
    body: dict[str, Any],
    settings: Settings,
    log_store: JsonlLogStore,
) -> Response:
    request_id = str(int(time.time() * 1000))
    upstream_url = _upstream_url(settings, endpoint)
    headers = _upstream_headers(request, settings)
    body = _build_upstream_body(body, settings)
    timeout = httpx.Timeout(settings.request_timeout_seconds)
    started = time.perf_counter()

    print("=== REQUEST BODY ===")
    print(body)
    print("=== END REQUEST BODY ===")

    if body.get("stream") is True:
        return await _forward_streaming(
            request_id=request_id,
            endpoint=endpoint,
            upstream_url=upstream_url,
            headers=headers,
            body=body,
            timeout=timeout,
            started=started,
            log_store=log_store,
        )

    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            upstream_response = await client.post(upstream_url, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            _log_error(
                log_store,
                request_id=request_id,
                endpoint=endpoint,
                upstream_url=upstream_url,
                body=body,
                started=started,
                error=str(exc),
            )
            raise HTTPException(status_code=502, detail="Upstream request timed out") from exc
        except httpx.HTTPError as exc:
            _log_error(
                log_store,
                request_id=request_id,
                endpoint=endpoint,
                upstream_url=upstream_url,
                body=body,
                started=started,
                error=str(exc),
            )
            raise HTTPException(status_code=502, detail="Upstream request failed") from exc

    response_body = _parse_response_body(upstream_response)
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    log_store.write(
        {
            "request_id": request_id,
            "endpoint": f"/v1/{endpoint}",
            "upstream_url": upstream_url,
            "status_code": upstream_response.status_code,
            "duration_ms": duration_ms,
            "request_body": body,
            "response_body": response_body,
        }
    )

    return Response(
        content=upstream_response.content,
        status_code=upstream_response.status_code,
        media_type=upstream_response.headers.get("content-type", "application/json"),
    )


async def _forward_streaming(
    *,
    request_id: str,
    endpoint: str,
    upstream_url: str,
    headers: dict[str, str],
    body: dict[str, Any],
    timeout: httpx.Timeout,
    started: float,
    log_store: JsonlLogStore,
) -> StreamingResponse:
    client = httpx.AsyncClient(timeout=timeout)

    try:
        stream_context = client.stream("POST", upstream_url, headers=headers, json=body)
        upstream_response = await stream_context.__aenter__()
    except httpx.TimeoutException as exc:
        await client.aclose()
        _log_error(
            log_store,
            request_id=request_id,
            endpoint=endpoint,
            upstream_url=upstream_url,
            body=body,
            started=started,
            error=str(exc),
        )
        raise HTTPException(status_code=502, detail="Upstream request timed out") from exc
    except httpx.HTTPError as exc:
        await client.aclose()
        _log_error(
            log_store,
            request_id=request_id,
            endpoint=endpoint,
            upstream_url=upstream_url,
            body=body,
            started=started,
            error=str(exc),
        )
        raise HTTPException(status_code=502, detail="Upstream request failed") from exc

    chunks: list[str] = []

    async def iterator() -> AsyncIterator[bytes]:
        try:
            async for chunk in upstream_response.aiter_bytes():
                chunks.append(chunk.decode("utf-8", errors="replace"))
                yield chunk
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            log_store.write(
                {
                    "request_id": request_id,
                    "endpoint": f"/v1/{endpoint}",
                    "upstream_url": upstream_url,
                    "status_code": upstream_response.status_code,
                    "duration_ms": duration_ms,
                    "request_body": body,
                    "stream_response_text": "".join(chunks),
                }
            )
            await stream_context.__aexit__(None, None, None)
            await client.aclose()

    return StreamingResponse(
        iterator(),
        status_code=upstream_response.status_code,
        media_type=upstream_response.headers.get("content-type", "text/event-stream"),
    )


def _log_error(
    log_store: JsonlLogStore,
    *,
    request_id: str,
    endpoint: str,
    upstream_url: str,
    body: dict[str, Any],
    started: float,
    error: str,
) -> None:
    duration_ms = round((time.perf_counter() - started) * 1000, 2)
    log_store.write(
        {
            "request_id": request_id,
            "endpoint": f"/v1/{endpoint}",
            "upstream_url": upstream_url,
            "status_code": 502,
            "duration_ms": duration_ms,
            "request_body": body,
            "error": error,
        }
    )
