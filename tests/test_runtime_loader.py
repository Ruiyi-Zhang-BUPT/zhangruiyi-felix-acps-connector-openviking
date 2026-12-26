"""Contract checks against the real acps-refactored loader when available."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from acps_connector_openviking import CONNECTOR, CONNECTOR_ID

ROOT = Path(__file__).resolve().parents[1]
CAPABILITY_FIELDS = {
    "id",
    "title",
    "description",
    "input_schema",
    "allowed_purposes",
    "max_data_class",
    "allow_raw_sensitive",
    "retention_days",
}


def test_manifest_uses_only_the_fixed_contract_fields():
    manifest = json.loads((ROOT / "acps-connector.json").read_text(encoding="utf-8"))
    assert set(manifest) == {
        "schema",
        "api_version",
        "connector_id",
        "version",
        "entrypoint",
        "provider_aic",
        "capabilities",
    }
    assert manifest["schema"] == "acps-r-connector/v0.2"
    assert manifest["api_version"] == "acps-r-connector-api/v0.2"
    assert manifest["connector_id"] == CONNECTOR_ID
    assert manifest["version"] == CONNECTOR.version
    assert manifest["entrypoint"] == "acps_connector_openviking:CONNECTOR"
    assert manifest["provider_aic"] == "1.2.156.3088.1.1.34C2.478BDF.3GF546.0JU4"
    assert manifest["capabilities"] == CONNECTOR.capabilities()
    for cap in manifest["capabilities"]:
        assert set(cap) == CAPABILITY_FIELDS
        assert cap["id"].startswith(CONNECTOR_ID + ".")
        assert cap["input_schema"]["type"] == "object"
        assert cap["allowed_purposes"]
        assert isinstance(cap["allow_raw_sensitive"], bool)
        assert isinstance(cap["retention_days"], int) and cap["retention_days"] > 0


def test_runtime_load_manifests_accepts_manifest():
    contract = pytest.importorskip("acps_refactored.native_runtime.connector_contract")
    loaded = contract.load_manifests([ROOT / "acps-connector.json"])
    assert len(loaded) == 1
    entry = loaded[0]
    assert entry.connector_id == "deerflow.openviking"
    assert entry.version == "0.1.0"
    assert entry.capability_count == 2
    assert entry.connector is CONNECTOR
    assert entry.origin == "deerflow.openviking"
