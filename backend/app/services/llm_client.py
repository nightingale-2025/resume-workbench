"""M8 无状态 OpenAI 兼容大模型客户端（支持 DeepSeek / 通义千问 / 智谱 / Kimi / 本地 Ollama）。

安全设计原则：
1. API Key 仅按次透传，绝不写入数据库、备份文件或日志；
2. 仅接收已完成前后端双重 PII 审计的脱敏文本；
3. 支持依赖注入自定义 HTTP 调用器，确保离线单元测试 100% 稳定。
"""

import json
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

import httpx

from app.schemas.job_dto import LlmClientConfig

JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", flags=re.DOTALL)

LlmTransportFn = Callable[[str, dict[str, str], dict[str, Any], int], dict[str, Any]]


def is_local_llm_endpoint(base_url: str) -> bool:
    """判断模型接口是否指向本机回环地址（如本地 Ollama）。"""
    host = (urlparse(base_url).hostname or "").lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def _default_http_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_sec: int,
) -> dict[str, Any]:
    with httpx.Client(timeout=timeout_sec) as client:
        resp = client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        if not isinstance(data, dict):
            raise ValueError("大模型返回内容非合法 JSON 对象")
        return data


def extract_json_object(raw_content: str) -> dict[str, Any]:
    """从大模型文本响应中提取首个合法 JSON 对象（兼容 Markdown 代码块包裹）。"""
    text = (raw_content or "").strip()
    if not text:
        raise ValueError("大模型返回空响应")

    fenced = JSON_FENCE_RE.search(text)
    if fenced:
        parsed = json.loads(fenced.group(1))
        if isinstance(parsed, dict):
            return parsed

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(text[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("未能从大模型回复中解析出合法 JSON 对象")


class OpenAICompatibleClient:
    """面向 OpenAI Chat Completions 协议的无状态轻量客户端。"""

    def __init__(self, post_fn: LlmTransportFn | None = None) -> None:
        self._post = post_fn or _default_http_post

    def complete_json(
        self,
        config: LlmClientConfig,
        api_key: str,
        system_prompt: str,
        user_prompt: str,
    ) -> dict[str, Any]:
        """发送仅含脱敏文本的 Prompt，返回解析后的结构化 JSON 字典。"""
        endpoint = f"{config.base_url.rstrip('/')}/chat/completions"
        headers: dict[str, str] = {"Content-Type": "application/json"}
        cleaned_key = (api_key or "").strip()
        if cleaned_key:
            headers["Authorization"] = f"Bearer {cleaned_key}"

        payload: dict[str, Any] = {
            "model": config.model,
            "temperature": config.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        body = self._post(endpoint, headers, payload, config.timeout_sec)
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ValueError("大模型响应缺少 choices 字段")
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise ValueError("大模型响应缺少有效文本内容")
        return extract_json_object(content)
