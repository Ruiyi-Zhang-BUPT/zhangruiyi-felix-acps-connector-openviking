# Acceptance evidence: acps-connector-openviking

Date: 2026-12-26 (Asia/Shanghai). Executed locally from this repository checkout.

## 1. Runtime loader contract (`acps-refactored` @ `af41f0c`)

Command (shared runtime source on `PYTHONPATH`, Python 3.12.15):

```bash
PYTHONPATH=/path/to/acps-refactored/src:src python -m pytest -o addopts= -q -ra
```

Result: all tests pass, including `tests/test_runtime_loader.py::test_runtime_load_manifests_accepts_manifest`
(real `acps_refactored.native_runtime.connector_contract.load_manifests` imported this repo's entrypoint,
validated manifest schema/api_version/connector_id/capability fields and matched `capabilities()`).
Manifest sha256 at this commit: `be1f8d670cdc7debb3737b6f12b80f8a6f46c0d64e5ab6f2f5623c7c7f47ff45`.

## 2. Test matrix (public seam + loopback HTTP fixture)

- success: real request shape (method/path/query/headers/body) asserted against the provider's documented contract.
- upstream error: HTTP error status and provider error payload/envelope -> `ConnectorUnavailableError` (`CAPABILITY_UNAVAILABLE`).
- missing credentials: invoke raises `ConnectorUnavailableError` before any HTTP request (no fake success).
- input validation: bad payload type, missing/blank text, bad enum, out-of-range/non-int/bool ints, unknown fields, unknown capability.
- manifest: fixed fields only; `capabilities()` equals manifest; capability id prefix `<connector_id>.`; purposes/max_data_class/allow_raw_sensitive/retention_days present.

## 3. G4 boundary (honest)

未验证真实外部调用：本机没有运行中的 OpenViking 服务及 `OPENVIKING_TOKEN`；仅本地 loopback HTTP fixture 契约测试通过。真实 OpenViking API 调用为 G4 缺口，需服务与凭据后复验。



## 4. Local run summary

- Interpreter: Python 3.12.15 (shared `acps-refactored/.venv`), pytest 9.2.0.
- Result: **42 passed**, 0 skipped, 0 failed. Full output saved in [pytest-output.txt](pytest-output.txt).
- The real loader contract test ran (not skipped): `tests/test_runtime_loader.py::test_runtime_load_manifests_accepts_manifest`.
