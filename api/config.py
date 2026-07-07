from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib
import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()

# 加载 .config 文件（TOML 格式）
config_path = Path(__file__).parent.parent / "config.toml"
if not config_path.exists():
    raise RuntimeError(f"配置文件不存在: {config_path}")

with open(config_path, "rb") as f:
    _config = tomllib.load(f)
    print("配置文件加载成功")
    print(_config)

@dataclass(frozen=True)
class Settings:
    llm_api_key: str | None
    llm_base_url: str
    local_proxy_token: str
    log_path: str
    request_timeout_seconds: float
    oci_model_mapping: dict[str, str] | None
    model_list: list[str] | None
    enable_x_search: bool
    enable_namespace_expansion: bool


def _get_config(attr_name: str, required: bool = False, default=None):
    """从 config 文件读取配置"""
    if attr_name in _config:
        return _config[attr_name]
    
    if required:
        raise RuntimeError(f"config 文件中缺少必需的配置项: {attr_name}")
    
    return default


def get_settings() -> Settings:
    llm_base_url = _get_config("LLM_BASE_URL", required=True)
    local_proxy_token = _get_config("LOCAL_PROXY_TOKEN", required=True)
    
    return Settings(
        llm_base_url=llm_base_url.rstrip("/"),
        local_proxy_token=local_proxy_token,
        log_path=_get_config("LOG_PATH", default="./logs/llm-proxy.jsonl"),
        request_timeout_seconds=float(_get_config("REQUEST_TIMEOUT_SECONDS", default="120")),
        llm_api_key=os.getenv("LLM_API_KEY"),
        oci_model_mapping=_get_config("OCI_MODEL_MAPPING"),
        model_list=_get_config("MODEL_LIST"),
        enable_x_search=_get_config("ENABLE_X_SEARCH", default="False"),
        enable_namespace_expansion=_get_config("ENABLE_NAMESPACE_EXPANSION", default="False"),
    )
