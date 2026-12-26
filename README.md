# acps-connector-openviking

ACPs-native connector for **OpenViking 长期记忆**, registered with the ACPs-R v0.2 external connector contract.

- connector_id: `deerflow.openviking`
- version: `0.1.0`
- entrypoint: `acps_connector_openviking:CONNECTOR` (`acps-connector.json` at repo root)
- protocol: ACPs-R v0.2 external connector contract; **no MCP/A2A** transport, adapters or SDK
- runtime dependencies: none (Python 3.12+ standard library only)

ACPs-native OpenViking long-term memory connector over the official HTTP API: assembled context search and memory writes.

## Capabilities

| capability id | allowed_purposes | max_data_class | allow_raw_sensitive | retention_days |
|---|---|---|---|---|
| `deerflow.openviking.search_context` | `memory-recall`, `context-assembly` | internal | false | 30 |
| `deerflow.openviking.add_memory` | `memory-write`, `long-term-memory` | sensitive_personal | false | 30 |

- `deerflow.openviking.search_context`：调用 OpenViking 官方 POST /api/v1/search/search（mode=context），检索当前用户的长期记忆、资源与技能，在 token 预算内返回注入就绪的 rendered 上下文、entries 条目与 stats 统计。
- `deerflow.openviking.add_memory`：调用 OpenViking 官方 POST /api/v1/content/write，把一段 UTF-8 文本写入当前用户记忆目录（viking://~/memories/<path>，默认 notes/acps-connector.md），默认 append 追加、mode=replace 可覆盖；wait=true 等待语义/向量索引刷新。

## Configuration

| 环境变量 | 必需 | 说明 |
|---|---|---|
| `OPENVIKING_TOKEN` | required | OpenViking API key；作为 `Authorization: Bearer <token>` 发送（官方推荐方式）。缺失时 invoke 抛 `ConnectorUnavailableError`（`CAPABILITY_UNAVAILABLE`）。 |
| `OPENVIKING_BASE_URL` | optional | 默认 `http://localhost:1933`（OpenViking 官方默认服务地址）。 |

Credentials are read from the connector process environment at invoke time (never from the manifest, never logged).

## Provider endpoints used (native REST / local engine)

- `POST {OPENVIKING_BASE_URL}/api/v1/search/search` with `mode="context"`（Retrieval API）
- `POST {OPENVIKING_BASE_URL}/api/v1/content/write`（Content API，写入 `viking://~/memories/...` 并 `wait=true`）

## Usage with the shared runtime

The connector is a trusted Python object imported by the ACPs-R native runtime. Install the package into the runtime's Python environment and register the manifest via `ACPS_CONNECTOR_SPECS` (colon-separated absolute manifest paths):

```bash
python -m pip install -e .
export ACPS_CONNECTOR_SPECS="$PWD/acps-connector.json"   # combine with other manifests using ':'
```

The runtime loads `acps_connector_openviking:CONNECTOR`, compares `capabilities()` with the manifest, and serves the capability through `POST /acps/v1/invoke` under consent, purpose, data-class and masking policy. The connector itself never returns allow/deny and never reads or writes consent/audit state.

Direct invocation (for tests / local debugging):

```python
from acps_connector_openviking import CONNECTOR

result = CONNECTOR.invoke("<capability id>", {...})
```

## Error semantics

- Missing credentials or upstream/transport failures raise `ConnectorUnavailableError` with message prefix `CAPABILITY_UNAVAILABLE:` and `code == "CAPABILITY_UNAVAILABLE"`. They are never converted into a fake success result.
- Invalid input raises `ConnectorInputError` (subclass of `ConnectorError` and `ValueError`); the runtime audits these as errors and returns `CAPABILITY_UNAVAILABLE` fail-closed.
- The ACPs-R runtime catches any connector exception and returns `allowed: false` with reason `CAPABILITY_UNAVAILABLE` (see `acps-refactored` `native_runtime/gateway.py`).

## G4 evidence boundary

未验证真实外部调用：本机没有运行中的 OpenViking 服务及 `OPENVIKING_TOKEN`；仅本地 loopback HTTP fixture 契约测试通过。真实 OpenViking API 调用为 G4 缺口，需服务与凭据后复验。

## Tests

```bash
python -m pytest -q
# with the real runtime loader on PYTHONPATH (runs the loader contract test too):
PYTHONPATH=/path/to/acps-refactored/src:src python -m pytest -q
```

Visible behaviour is tested at the public connector seam (`CONNECTOR.invoke` / `capabilities`) against a local loopback HTTP fixture shaped like the provider's documented responses: success, upstream error, missing credentials, input validation, and the real `acps_refactored.native_runtime.connector_contract.load_manifests` check when the runtime is available.

## Documentation

- [docs/research.md](docs/research.md): primary sources, endpoint decisions, uncertainty.
- [docs/spec.md](docs/spec.md): to-spec synthesis.
- [docs/tickets/](docs/tickets/): to-tickets vertical slices.
- [docs/acceptance/README.md](docs/acceptance/README.md): local verification evidence and G4 boundary.

## License

Apache-2.0. See [LICENSE](LICENSE).
