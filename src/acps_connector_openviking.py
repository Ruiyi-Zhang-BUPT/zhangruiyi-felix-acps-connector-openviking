"""ACPs-native connector for OpenViking long-term memory (official HTTP API).

Capabilities:

* ``deerflow.openviking.search_context`` -- ``POST /api/v1/search/search`` with
  ``mode="context"``: returns assembled, injection-ready context plus entries.
* ``deerflow.openviking.add_memory`` -- ``POST /api/v1/content/write``: writes
  a UTF-8 Markdown/text note under the current user's memory home alias
  ``viking://~/memories/`` and waits for the semantic/vector refresh.

Configuration: ``OPENVIKING_TOKEN`` (required; sent as
``Authorization: Bearer <token>``), ``OPENVIKING_BASE_URL`` (default
``http://localhost:1933``).

Uncertainty note: the request/response shapes follow the official OpenViking
reference API (Retrieval API and Content API) published at docs.openviking.ai;
older OpenViking server releases may not implement these routes.  This
connector never fabricates a result: any transport/protocol error is raised as
``CAPABILITY_UNAVAILABLE``.

Native REST/local engine only: no SDK, no protocol adapter, no third-party dependency.
"""

from __future__ import annotations

import copy
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Mapping

__all__ = [
    "CAPABILITY_ADD_MEMORY",
    "CAPABILITY_SEARCH_CONTEXT",
    "CAPABILITY_UNAVAILABLE",
    "CONNECTOR",
    "CONNECTOR_ID",
    "DEFAULT_BASE_URL",
    "DEFAULT_MEMORY_PATH",
    "Connector",
    "ConnectorError",
    "ConnectorInputError",
    "ConnectorUnavailableError",
]

CONNECTOR_ID = "deerflow.openviking"
CAPABILITY_SEARCH_CONTEXT = "deerflow.openviking.search_context"
CAPABILITY_ADD_MEMORY = "deerflow.openviking.add_memory"
CAPABILITY_UNAVAILABLE = "CAPABILITY_UNAVAILABLE"
VERSION = "0.1.0"
DEFAULT_BASE_URL = "http://localhost:1933"
DEFAULT_MEMORY_PATH = "notes/acps-connector.md"
_MEMORY_URI_PREFIX = "viking://~/memories/"


class ConnectorError(RuntimeError):
    """Base error for this connector."""


class ConnectorUnavailableError(ConnectorError):
    """The capability cannot be fulfilled (missing credentials, upstream error)."""

    code = CAPABILITY_UNAVAILABLE

    def __init__(self, message: str) -> None:
        if not message.startswith(CAPABILITY_UNAVAILABLE):
            message = f"{CAPABILITY_UNAVAILABLE}: {message}"
        super().__init__(message)


class ConnectorInputError(ConnectorError, ValueError):
    """The caller supplied an invalid payload."""


_CAPABILITIES: list[dict[str, Any]] = [
    {
        "id": CAPABILITY_SEARCH_CONTEXT,
        "title": "OpenViking：检索并组装长期记忆上下文",
        "description": (
            "调用 OpenViking 官方 POST /api/v1/search/search（mode=context），"
            "检索当前用户的长期记忆、资源与技能，在 token 预算内返回注入就绪的 rendered 上下文、"
            "entries 条目与 stats 统计。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "description": "检索问题或任务描述",
                },
                "max_tokens": {
                    "type": "integer",
                    "minimum": 64,
                    "maximum": 32000,
                    "default": 1600,
                    "description": "上下文 token 预算（64-32000，默认 1600）",
                },
                "session_id": {
                    "type": "string",
                    "description": "可选：会话 ID，用于 query expansion / dedup",
                },
                "purpose": {
                    "type": "string",
                    "enum": ["chat", "coding"],
                    "description": "可选：六桶配额预设 chat 或 coding",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "allowed_purposes": ["memory-recall", "context-assembly"],
        "max_data_class": "internal",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    },
    {
        "id": CAPABILITY_ADD_MEMORY,
        "title": "OpenViking：写入长期记忆",
        "description": (
            "调用 OpenViking 官方 POST /api/v1/content/write，把一段 UTF-8 文本写入当前用户记忆目录"
            "（viking://~/memories/<path>，默认 notes/acps-connector.md），默认 append 追加、"
            "mode=replace 可覆盖；wait=true 等待语义/向量索引刷新。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "content": {
                    "type": "string",
                    "minLength": 1,
                    "description": "要写入的 UTF-8 文本内容",
                },
                "path": {
                    "type": "string",
                    "description": "可选：相对 viking://~/memories/ 的 .md/.txt 路径（默认 notes/acps-connector.md）",
                },
                "mode": {
                    "type": "string",
                    "enum": ["append", "replace"],
                    "default": "append",
                    "description": "append 追加或新建（默认），replace 覆盖或新建",
                },
            },
            "required": ["content"],
            "additionalProperties": False,
        },
        "allowed_purposes": ["memory-write", "long-term-memory"],
        "max_data_class": "sensitive_personal",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    },
]


def _require_object(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ConnectorInputError("payload must be a JSON object")
    return payload


def _reject_unknown(payload: dict[str, Any], allowed: set[str]) -> None:
    unexpected = sorted(key for key in payload if key not in allowed)
    if unexpected:
        raise ConnectorInputError(f"unexpected payload field(s): {', '.join(unexpected)}")


def _require_text(payload: dict[str, Any], name: str) -> str:
    value = payload.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ConnectorInputError(f"'{name}' must be a non-empty string")
    return value


def _optional_text(payload: dict[str, Any], name: str) -> str | None:
    value = payload.get(name)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConnectorInputError(f"'{name}' must be a non-empty string when supplied")
    return value


def _optional_int(
    payload: dict[str, Any], name: str, *, default: int, minimum: int, maximum: int
) -> int:
    value = payload.get(name)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConnectorInputError(f"'{name}' must be an integer")
    if value < minimum or value > maximum:
        raise ConnectorInputError(f"'{name}' must be between {minimum} and {maximum}")
    return value


def _memory_uri(raw_path: Any) -> str:
    if raw_path is None:
        path = DEFAULT_MEMORY_PATH
    else:
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ConnectorInputError("'path' must be a non-empty relative path when supplied")
        path = raw_path.strip()
    if path.startswith("/") or "://" in path or "\\" in path:
        raise ConnectorInputError("'path' must be a relative path under viking://~/memories/")
    if any(ord(char) < 32 or ord(char) == 127 for char in path):
        raise ConnectorInputError("'path' must not contain control characters")
    if any(part in ("", ".", "..") for part in path.split("/")):
        raise ConnectorInputError("'path' contains invalid path segments")
    if not path.endswith((".md", ".txt")):
        raise ConnectorInputError("'path' must end with .md or .txt")
    return _MEMORY_URI_PREFIX + path


class Connector:
    """OpenViking REST connector (native HTTP JSON API)."""

    connector_id = CONNECTOR_ID
    version = VERSION

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._env = env
        self._timeout = timeout

    def capabilities(self) -> list[dict[str, Any]]:
        """Return the capability declarations (a deep copy of the manifest)."""
        return copy.deepcopy(_CAPABILITIES)

    # ------------------------------------------------------------------ env
    def _get(self, name: str, default: str | None = None) -> str | None:
        env = self._env if self._env is not None else os.environ
        value = env.get(name, default)
        if isinstance(value, str):
            value = value.strip()
        return value or None

    def _headers(self) -> tuple[str, dict[str, str]]:
        token = self._get("OPENVIKING_TOKEN")
        if not token:
            raise ConnectorUnavailableError(
                "OPENVIKING_TOKEN is not configured (sent as Authorization: Bearer)"
            )
        base_url = self._get("OPENVIKING_BASE_URL", DEFAULT_BASE_URL) or DEFAULT_BASE_URL
        if not base_url.startswith(("http://", "https://")):
            raise ConnectorUnavailableError("OPENVIKING_BASE_URL must be an http(s) URL")
        return base_url.rstrip("/"), {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    # ---------------------------------------------------------------- http
    def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        base_url, headers = self._headers()
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            base_url + path, data=data, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise ConnectorUnavailableError(
                f"OpenViking HTTP {exc.code}: {_http_error_detail(exc)}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ConnectorUnavailableError(
                f"OpenViking request failed ({type(exc).__name__})"
            ) from exc
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConnectorUnavailableError("OpenViking returned invalid JSON") from exc
        if not isinstance(parsed, dict):
            raise ConnectorUnavailableError("OpenViking returned an unexpected response")
        status = parsed.get("status")
        if status == "error":
            error = parsed.get("error") if isinstance(parsed.get("error"), dict) else {}
            raise ConnectorUnavailableError(
                f"OpenViking error {error.get('code')}: {str(error.get('message', ''))[:300]}"
            )
        if status != "ok":
            raise ConnectorUnavailableError(
                "OpenViking returned an unexpected response envelope (status != 'ok')"
            )
        result = parsed.get("result")
        if not isinstance(result, dict):
            raise ConnectorUnavailableError("OpenViking response is missing result object")
        return result

    # --------------------------------------------------------------- invoke
    def invoke(self, capability_id: str, payload: dict) -> dict[str, Any]:
        """Invoke one OpenViking memory capability."""
        if capability_id == CAPABILITY_SEARCH_CONTEXT:
            return self._search_context(payload)
        if capability_id == CAPABILITY_ADD_MEMORY:
            return self._add_memory(payload)
        raise KeyError(f"unknown capability: {capability_id!r}")

    def _search_context(self, payload: Any) -> dict[str, Any]:
        payload = _require_object(payload)
        _reject_unknown(payload, {"query", "max_tokens", "session_id", "purpose"})
        query = _require_text(payload, "query")
        max_tokens = _optional_int(
            payload, "max_tokens", default=1600, minimum=64, maximum=32000
        )
        session_id = _optional_text(payload, "session_id")
        purpose = payload.get("purpose")
        if purpose is not None and purpose not in ("chat", "coding"):
            raise ConnectorInputError("'purpose' must be 'chat' or 'coding'")

        body: dict[str, Any] = {
            "query": query,
            "mode": "context",
            "max_tokens": max_tokens,
        }
        if session_id is not None:
            body["session_id"] = session_id
        if purpose is not None:
            body["purpose"] = purpose

        result = self._post_json("/api/v1/search/search", body)
        return {
            "capability_id": CAPABILITY_SEARCH_CONTEXT,
            "query": query,
            "rendered": result.get("rendered", ""),
            "digest": result.get("digest", ""),
            "entries": result.get("entries", []),
            "stats": result.get("stats", {}),
        }

    def _add_memory(self, payload: Any) -> dict[str, Any]:
        payload = _require_object(payload)
        _reject_unknown(payload, {"content", "path", "mode"})
        content = _require_text(payload, "content")
        mode = payload.get("mode", "append")
        if mode is None:
            mode = "append"
        if mode not in ("append", "replace"):
            raise ConnectorInputError("'mode' must be 'append' or 'replace'")
        uri = _memory_uri(payload.get("path"))

        result = self._post_json(
            "/api/v1/content/write",
            {"uri": uri, "content": content, "mode": mode, "wait": True},
        )
        return {
            "capability_id": CAPABILITY_ADD_MEMORY,
            "uri": result.get("uri", uri),
            "mode": result.get("mode", mode),
            "written_bytes": result.get("written_bytes"),
            "semantic_status": result.get("semantic_status"),
            "vector_status": result.get("vector_status"),
            "task_id": result.get("task_id"),
        }


def _http_error_detail(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read(4096)
        body = json.loads(raw.decode("utf-8", errors="replace"))
    except Exception:  # noqa: BLE001 - best-effort provider message only
        return f"HTTP {exc.code}"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict):
            return f"{error.get('code')}: {str(error.get('message', ''))[:300]}"
        message = body.get("message") or body.get("detail")
        if message is not None:
            return str(message)[:300]
    return f"HTTP {exc.code}"


CONNECTOR = Connector()
