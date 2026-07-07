# Project Architecture

## Purpose

This project is a small FastAPI LLM proxy demo. It lets an autonomous agent call a local OpenAI-compatible API while keeping the real upstream LLM API key out of the agent configuration.

The proxy is designed for local VM use. Bind it to `127.0.0.1` unless you intentionally want to expose it.

## Request Flow

1. The agent sends a request to `http://127.0.0.1:8000/v1/responses` or `/v1/chat/completions`.
2. The request uses `Authorization: Bearer <LOCAL_PROXY_TOKEN>`.
3. The proxy validates the local token.
4. The proxy forwards the JSON body to the configured upstream `LLM_BASE_URL`.
5. The proxy replaces the local token with `Authorization: Bearer <LLM_API_KEY>`.
6. The upstream response is returned to the agent.
7. The full request and response are written to the JSONL log file.

## Main Files

- `api/main.py`: FastAPI app, route definitions, local token validation, JSON request parsing.
- `api/config.py`: Environment variable loading and validation.
- `api/proxy.py`: Upstream request forwarding, streaming passthrough, error handling.
- `api/logging_store.py`: JSONL file writer for request/response observability.
- `pyproject.toml`: `uv` project metadata and runtime dependencies.
- `README.md`: Setup and usage instructions.

## Configuration

Required environment variables:

- `LLM_BASE_URL`: Upstream OpenAI-compatible base URL, for example `https://api.openai.com/v1`.
- `LLM_API_KEY`: Real upstream API key. Never put this in the agent config.
- `LOCAL_PROXY_TOKEN`: Local token used by the agent when calling this proxy.

Optional environment variables:

- `LOG_PATH`: JSONL log path. Defaults to `./logs/llm-proxy.jsonl`.
- `REQUEST_TIMEOUT_SECONDS`: Upstream request timeout. Defaults to `120`.
- `ENABLE_NAMESPACE_EXPANSION`: Expand namespace-type tools to function-type tools for OCI compatibility. Defaults to `false`.

## Logging Notes

The log intentionally stores full model inputs and outputs for observability. Do not treat the log file as harmless telemetry. It can contain prompts, secrets included in prompts, tool outputs, and model responses.

This demo does not implement log rotation, encryption, retention, or redaction.

## Maintenance Notes

To add another OpenAI-compatible endpoint, add a FastAPI route in `api/main.py` and call `forward_request` with the upstream path without the `/v1/` prefix.

Do not log headers unless there is a specific need. Authorization headers and API keys must not be written to logs.

Keep dependencies minimal. Ask before adding production dependencies.
