# 本地 LLM 代理

一个极简的 FastAPI 演示代理，适用于 OpenAI 兼容的 LLM API。该代理使用本地令牌与本地地址通信；真正的上游 API 密钥仅存在于代理进程环境中。

此演示支持：

- `POST /v1/responses`

- `POST /v1/chat/completions`

- `GET /v1/models` （自定义模型列表）

- 非流式 JSON 响应

- `stream: true` SSE 直通

- 模型输入输出的完整 JSONL 日志记录

- OCI 兼容性功能：模型名称映射、x_search 工具插入、namespace 工具展开

## 设置

使用 `uv` 安装依赖项：

```powershell

uv sync

```

设置环境变量：

```powershell
$env:LLM_API_KEY = "sk-real-upstream-key"
```

```shell
export LLM_API_KEY="sk-real-upstream-key"
```

运行代理（仅本机访问）：

```shell

uv run python -m api.server

```

如果需要从其他机器远程访问：

```shell
uv run python -m api.server --public
```

`--public` 会监听 `0.0.0.0:8000`。这只表示程序接受外部连接；还需要 VM 操作系统防火墙和云厂商安全组同时放行 TCP `8000`。

## 用法

健康检查：

```powershell
curl http://127.0.0.1:8000/health

```

响应 API 示例：

```powershell
curl http://127.0.0.1:8000/v1/responses `

-H "Authorization: Bearer local-agent-token" `

-H "Content-Type: application/json" `

-d '{

"model": "gpt-4.1-mini",

"input": "用一句话说你好。"

}'
```

聊天自动补全示例：

```powershell
curl http://127.0.0.1:8000/v1/chat/completions `

-H "Authorization: Bearer local-agent-token" `

-H "Content-Type: application/json" `

-d '{

"model": "gpt-4.1-mini",

"messages": [

{"role": "user", "content": "用一句话打个招呼。"}

]

}'
```

配置您的代理：

- 基本 URL：`http://127.0.0.1:8000/v1`

- API 密钥/令牌：`LOCAL_PROXY_TOKEN` 的值

请勿在代理配置中填写真实的 `LLM_API_KEY`。

## 配置

编辑 `config.toml` 文件配置代理行为：

### 必填项

- `LLM_BASE_URL`: 上游 OpenAI 兼容的基础 URL
- `LOCAL_PROXY_TOKEN`: 本地代理令牌，用于客户端调用此代理

### 可选功能

- `LOG_PATH`: JSONL 日志路径，默认为 `./logs/llm-proxy.jsonl`
- `LLM_API_KEY`: 真实的上游 API 密钥（也可通过环境变量设置）
- `REQUEST_TIMEOUT_SECONDS`: 上游请求超时时间，默认为 120 秒
- `MODEL_LIST`: 自定义模型列表，用于 `/v1/models` 接口
- `ENABLE_X_SEARCH`: 是否在请求中插入原生 x_search 工具，默认为 false
- `OCI_MODEL_MAPPING`: 模型名称映射表，用于转换客户端传入的模型名称
- `ENABLE_NAMESPACE_EXPANSION`: 是否展开 namespace 类型的工具为 function 类型，默认为 false

### OCI 兼容性功能

此代理针对 OCI Generative AI 提供了以下兼容性功能：

1. **模型名称映射**：通过 `OCI_MODEL_MAPPING` 配置，将客户端传入的简短模型名称（如 `gpt-5.5`）转换为 OCI 完整名称（如 `openai.gpt-5.5`）

2. **x_search 工具插入**：通过 `ENABLE_X_SEARCH = true`，自动在请求中插入 OCI grok 模型支持的原生 x_search 工具

3. **namespace 工具展开**：通过 `ENABLE_NAMESPACE_EXPANSION = true`，将 OCI response API 不支持的 namespace 类型工具展开为 function 类型工具。例如：
   ```json
   {
     "type": "namespace",
     "name": "codex_app",
     "tools": [
       {"type": "function", "name": "navigate_to_codex_page"}
     ]
   }
   ```
   转换为：
   ```json
   [
     {"type": "function", "name": "navigate_to_codex_page"}
   ]
   ```

## 日志

日志以 JSON 格式写入 `LOG_PATH` 目录，默认路径为 `./logs/llm-proxy.jsonl`。

每条日志记录包含完整的请求体和完整的模型响应体或流式 SSE 文本。这些日志可能包含提示信息、工具数据、提示信息中包含的密钥以及模型输出。请在虚拟机上保护此文件。

## 手动验证

语法检查：

```powershell

uv run python -m py_compile .\api\*.py

```

预期行为：

- 缺少或无效的本地令牌返回 `401`

- 格式错误的 JSON 返回 `400`

- 上游连接失败或超时返回 `502`

- 上游 API 错误在可行的情况下会传递上游状态码和响应体

