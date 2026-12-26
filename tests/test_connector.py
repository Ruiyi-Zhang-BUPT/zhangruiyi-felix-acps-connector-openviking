"""Behaviour tests for deerflow.openviking against a loopback OpenViking-shaped API."""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest

from acps_connector_openviking import (
    CAPABILITY_ADD_MEMORY,
    CAPABILITY_SEARCH_CONTEXT,
    CONNECTOR,
    CONNECTOR_ID,
    Connector,
    ConnectorInputError,
    ConnectorUnavailableError,
)

ROOT = Path(__file__).resolve().parents[1]


def _env(base_url: str) -> dict[str, str]:
    return {"OPENVIKING_TOKEN": "ov-secret-key", "OPENVIKING_BASE_URL": base_url}


def _write_ok(uri: str, mode: str) -> dict:
    return {
        "status": "ok",
        "result": {
            "uri": uri,
            "root_uri": "viking://user/default/memories/notes",
            "context_type": "memory",
            "mode": mode,
            "written_bytes": 42,
            "content_updated": True,
            "semantic_status": "complete",
            "vector_status": "complete",
            "queue_status": None,
        },
    }


def test_manifest_and_capabilities_agree():
    manifest = json.loads((ROOT / "acps-connector.json").read_text(encoding="utf-8"))
    assert manifest["connector_id"] == CONNECTOR_ID
    assert manifest["entrypoint"] == "acps_connector_openviking:CONNECTOR"
    assert manifest["capabilities"] == CONNECTOR.capabilities()
    assert [cap["id"] for cap in manifest["capabilities"]] == [
        CAPABILITY_SEARCH_CONTEXT,
        CAPABILITY_ADD_MEMORY,
    ]
    assert all(cap["id"].startswith(CONNECTOR_ID + ".") for cap in manifest["capabilities"])
    assert all(len(cap["allowed_purposes"]) >= 2 for cap in manifest["capabilities"])


def test_search_context_posts_official_context_search(make_api):
    def responder(request):
        return 200, {
            "status": "ok",
            "result": {
                "entries": [
                    {
                        "uri": "viking://user/default/memories/events/2026/07/14/tier_design.md",
                        "category": "events",
                        "score": 0.45,
                        "detail": "full",
                        "text": "# Summary\nTier defaults now adapt per category.",
                        "origin": "self",
                    }
                ],
                "rendered": '<memory uri="viking://user/default/memories/events/tier_design.md">x</memory>',
                "digest": "",
                "stats": {"candidates": 13, "returned": 1, "max_tokens": 3000, "used_tokens": 210},
            },
        }

    api = make_api(responder)
    connector = Connector(env=_env(api.url))
    result = connector.invoke(
        CAPABILITY_SEARCH_CONTEXT,
        {
            "query": "continue that refactor",
            "max_tokens": 3000,
            "session_id": "cc-1a2b3c",
            "purpose": "coding",
        },
    )
    assert len(api.requests) == 1
    request = api.requests[0]
    assert request["method"] == "POST"
    assert request["path"] == "/api/v1/search/search"
    assert request["headers"]["authorization"] == "Bearer ov-secret-key"
    assert request["headers"]["content-type"] == "application/json"
    assert json.loads(request["body"]) == {
        "query": "continue that refactor",
        "mode": "context",
        "max_tokens": 3000,
        "session_id": "cc-1a2b3c",
        "purpose": "coding",
    }
    assert result["capability_id"] == CAPABILITY_SEARCH_CONTEXT
    assert result["query"] == "continue that refactor"
    assert result["rendered"].startswith("<memory")
    assert result["entries"][0]["category"] == "events"
    assert result["digest"] == ""
    assert result["stats"]["returned"] == 1


def test_search_context_defaults_do_not_send_optional_fields(make_api):
    api = make_api(
        lambda request: (
            200,
            {"status": "ok", "result": {"entries": [], "rendered": "", "digest": "", "stats": {}}},
        )
    )
    connector = Connector(env=_env(api.url))
    result = connector.invoke(CAPABILITY_SEARCH_CONTEXT, {"query": "x"})
    assert json.loads(api.requests[0]["body"]) == {
        "query": "x",
        "mode": "context",
        "max_tokens": 1600,
    }
    assert result["entries"] == []
    assert result["rendered"] == ""


def test_add_memory_defaults_to_append_under_memory_home_alias(make_api):
    api = make_api(lambda request: (200, _write_ok("viking://~/memories/notes/acps-connector.md", "append")))
    connector = Connector(env=_env(api.url))
    result = connector.invoke(
        CAPABILITY_ADD_MEMORY, {"content": "The user prefers concise answers."}
    )
    request = api.requests[0]
    assert request["method"] == "POST"
    assert request["path"] == "/api/v1/content/write"
    assert request["headers"]["authorization"] == "Bearer ov-secret-key"
    assert json.loads(request["body"]) == {
        "uri": "viking://~/memories/notes/acps-connector.md",
        "content": "The user prefers concise answers.",
        "mode": "append",
        "wait": True,
    }
    assert result["capability_id"] == CAPABILITY_ADD_MEMORY
    assert result["uri"] == "viking://~/memories/notes/acps-connector.md"
    assert result["mode"] == "append"
    assert result["written_bytes"] == 42
    assert result["semantic_status"] == "complete"


def test_add_memory_custom_path_and_replace(make_api):
    uri = "viking://~/memories/preferences/style.md"
    api = make_api(lambda request: (200, _write_ok(uri, "replace")))
    connector = Connector(env=_env(api.url))
    result = connector.invoke(
        CAPABILITY_ADD_MEMORY,
        {"content": "Use bullet points.", "path": "preferences/style.md", "mode": "replace"},
    )
    assert json.loads(api.requests[0]["body"]) == {
        "uri": uri,
        "content": "Use bullet points.",
        "mode": "replace",
        "wait": True,
    }
    assert result["uri"] == uri
    assert result["mode"] == "replace"


def test_add_memory_accepts_unicode_and_spaces_in_relative_path(make_api):
    uri = "viking://~/memories/笔记/我的 偏好.md"
    api = make_api(lambda request: (200, _write_ok(uri, "append")))
    connector = Connector(env=_env(api.url))
    result = connector.invoke(
        CAPABILITY_ADD_MEMORY, {"content": "Use Chinese.", "path": "笔记/我的 偏好.md"}
    )
    assert json.loads(api.requests[0]["body"])["uri"] == uri
    assert result["uri"] == uri


def test_http_error_envelope_is_unavailable(make_api):
    api = make_api(
        lambda request: (
            403,
            {"status": "error", "error": {"code": "PERMISSION_DENIED", "message": "no access"}},
        )
    )
    connector = Connector(env=_env(api.url))
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        connector.invoke(CAPABILITY_SEARCH_CONTEXT, {"query": "x"})
    message = str(excinfo.value)
    assert "CAPABILITY_UNAVAILABLE" in message
    assert "403" in message
    assert "PERMISSION_DENIED" in message
    assert "ov-secret-key" not in message


def test_200_error_envelope_is_unavailable(make_api):
    api = make_api(
        lambda request: (
            200,
            {"status": "error", "error": {"code": "INVALID_ARGUMENT", "message": "bad query"}},
        )
    )
    connector = Connector(env=_env(api.url))
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        connector.invoke(CAPABILITY_SEARCH_CONTEXT, {"query": "x"})
    assert "INVALID_ARGUMENT" in str(excinfo.value)


def test_malformed_envelope_is_unavailable(make_api):
    api = make_api(lambda request: (200, {"result": {"rendered": "unexpected"}}))
    connector = Connector(env=_env(api.url))
    with pytest.raises(ConnectorUnavailableError):
        connector.invoke(CAPABILITY_SEARCH_CONTEXT, {"query": "x"})


def test_missing_credentials_is_unavailable_without_any_request(monkeypatch):
    monkeypatch.delenv("OPENVIKING_TOKEN", raising=False)
    monkeypatch.delenv("OPENVIKING_BASE_URL", raising=False)
    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(CAPABILITY_SEARCH_CONTEXT, {"query": "x"})
    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"
    assert "OPENVIKING_TOKEN" in str(excinfo.value)


def test_unreachable_endpoint_is_unavailable():
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    connector = Connector(
        env={"OPENVIKING_TOKEN": "t", "OPENVIKING_BASE_URL": f"http://127.0.0.1:{port}"},
        timeout=2.0,
    )
    with pytest.raises(ConnectorUnavailableError):
        connector.invoke(CAPABILITY_ADD_MEMORY, {"content": "x"})


@pytest.mark.parametrize(
    "payload",
    [
        "not-an-object",
        {},
        {"query": ""},
        {"query": "   "},
        {"query": "x", "max_tokens": 63},
        {"query": "x", "max_tokens": 32001},
        {"query": "x", "max_tokens": "1600"},
        {"query": "x", "max_tokens": True},
        {"query": "x", "session_id": ""},
        {"query": "x", "purpose": "other"},
        {"query": "x", "target_uri": "viking://resources"},
        {"query": "x", "unknown": 1},
    ],
)
def test_search_context_input_validation(payload):
    connector = Connector(env={"OPENVIKING_TOKEN": "t"})
    with pytest.raises(ConnectorInputError):
        connector.invoke(CAPABILITY_SEARCH_CONTEXT, payload)


@pytest.mark.parametrize(
    "payload",
    [
        "not-an-object",
        {},
        {"content": ""},
        {"content": "   "},
        {"content": 1},
        {"content": "x", "mode": "create"},
        {"content": "x", "mode": "upsert"},
        {"content": "x", "path": "/abs.md"},
        {"content": "x", "path": "viking://~/memories/a.md"},
        {"content": "x", "path": "../escape.md"},
        {"content": "x", "path": "notes/../../escape.md"},
        {"content": "x", "path": "notes/a.exe"},
        {"content": "x", "path": ""},
        {"content": "x", "path": "notes/a\n.md"},
        {"content": "x", "path": "notes\\a.md"},
        {"content": "x", "extra": 1},
    ],
)
def test_add_memory_input_validation(payload):
    connector = Connector(env={"OPENVIKING_TOKEN": "t"})
    with pytest.raises(ConnectorInputError):
        connector.invoke(CAPABILITY_ADD_MEMORY, payload)


def test_unknown_capability_is_rejected():
    connector = Connector(env={"OPENVIKING_TOKEN": "t"})
    with pytest.raises(KeyError):
        connector.invoke("deerflow.openviking.nope", {})
