# Spec: acps-connector-openviking

## Problem Statement

DeerFlow 原先只把 OpenViking 列为 MCP 插件（builtin.json `openviking`），没有 ACPs 原生 connector；用户 R-05 要求独立新立项，用 OpenViking 官方 HTTP 接口重写其长期记忆/资源管理语义。

## Solution

新建独立仓库 `zhangruiyi-felix-acps-connector-openviking`，提供 ACPs-R v0.2 manifest 与 `acps_connector_openviking:CONNECTOR`，实现 `search_context`（官方 context 检索）与 `add_memory`（官方 content write）；无 MCP/A2A、无第三方依赖。

## User Stories

1. 作为长期记忆型 Agent，我希望用自然语言 query 检索 OpenViking 记忆并得到可直接注入的 rendered 上下文。
2. 作为调用方，我希望设置 max_tokens 预算，以便控制上下文长度。
3. 作为调用方，我希望选择 purpose=chat/coding 预设或传入 session_id，以便获得更贴合场景的召回。
4. 作为调用方，我希望拿到 entries、digest、stats，以便展示召回来源和预算使用情况。
5. 作为调用方，我希望把一段新知识写入长期记忆目录，以便后续检索能召回它。
6. 作为调用方，我希望默认 append 到固定笔记文件，以便增量记录且不覆盖已有记忆。
7. 作为调用方，我希望自定义 `.md`/`.txt` 相对路径并可用 replace 覆盖，以便整理记忆结构。
8. 作为调用方，我希望写入时等待语义/向量刷新（wait=true），以便写完即可检索。
9. 作为安全负责人，我希望路径校验阻止目录穿越和 URI 注入，token 只从环境读取且不出现在错误中。
10. 作为运行时，我希望缺凭据/上游错误统一经异常映射为 `CAPABILITY_UNAVAILABLE`，由 runtime 写错误审计。
11. 作为维护者，我希望 manifest 严格使用固定字段并通过真实 loader 校验。
12. 作为验收者，我希望文档注明接口依据的官方文档版本与旧版 server 兼容性不确定性。

## Implementation Decisions

- Independent repository `acps-connector-openviking` under `acps-connectors/`, fixed `connector_id=deerflow.openviking`; version `0.1.0`; provider AIC `1.2.156.3088.1.1.34C2.478BDF.3GF546.0JU4`.
- Root `acps-connector.json` uses exactly the seven fixed manifest fields and eight fixed capability fields from `external-connector-contract.md` / `connector_contract.py`; any extra field makes the runtime loader exit 2.
- Entrypoint `acps_connector_openviking:CONNECTOR` is a single top-level module under `src/` exposing `capabilities()` (deep copy equal to the manifest) and `invoke(capability_id, payload)`; runtime imports it in-process, no separate port.
- Implementation calls the provider's native REST API directly with the Python standard library (`urllib.request`), or, for randnum, the local `random` engine; no MCP/A2A transport, SDK or adapter.
- Environment configuration only: `OPENVIKING_TOKEN`, `OPENVIKING_BASE_URL`. Missing credentials raise `ConnectorUnavailableError` (`CAPABILITY_UNAVAILABLE`) before any upstream call; provider/transport errors also raise it. Errors never include secret values.
- Input validation happens before any network call: payload must be an object, unknown fields rejected, required strings non-empty, integers not bool, ranges enforced; violations raise `ConnectorInputError` (`ConnectorError` + `ValueError`).
- Results are canonical dicts with `capability_id` plus provider data normalised for the caller; the connector never returns allow/deny and never touches consent/audit storage.
- Purpose vocabulary and data-class metadata live in the manifest (`allowed_purposes` non-empty, at least one capability with ≥2 purposes; `allow_raw_sensitive=false`; `retention_days=30`), so the runtime policy layer can reject purpose mismatches and mask sensitive payloads.

## Testing Decisions

- Good tests verify external behaviour at the public seam (`CONNECTOR.invoke`, `CONNECTOR.capabilities`, the manifest and the runtime `load_manifests` API), not private helpers; expected values come from the provider's documented request/response shapes.
- Loopback HTTP fixture (`tests/conftest.py`, `ThreadingHTTPServer` on 127.0.0.1) records the real HTTP request (method, path, query, headers, body) and returns documented-shaped payloads; no external network is used.
- Covered: success request/response mapping; upstream HTTP error; provider business error/envelope; missing credentials (no request made, `CAPABILITY_UNAVAILABLE`); unreachable endpoint; input validation matrix; unknown capability; manifest ↔ `capabilities()` equality; real `load_manifests` contract test when the runtime is on `PYTHONPATH`.
- Tests run under pytest on Python 3.12 and 3.13 (CI matrix); in CI without the shared runtime installed, the loader test skips, while local acceptance runs it with the pinned runtime checkout.

## Out of Scope

- MCP/A2A compatibility endpoints or SDKs.
- Write/update capabilities not listed above (read-only for Tencent Docs, Notion, Atlassian; OpenViking exposes the two documented memory operations; randnum is local only).
- Real external credential verification in G2 (needs user credentials; G4 evidence is separate and realistic about gaps).
- Consent/audit/masking logic (belongs to the shared runtime; connector must not implement or bypass it).
- Hosting a separate server or adding runtime code to the main projects.

## Further Notes

- Acceptance evidence lives in `docs/acceptance/README.md`; each repo pins its manifest sha256 there after the final commit.
- Contract details were verified against the actual `acps-refactored` source (`connector_contract.py`, `connectors.py`) at commit `af41f0c`, not only the prose contract.
- Local loopback fixture tests are contract evidence, not evidence of a real external call; see the G4 note in the README.
