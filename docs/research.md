# 调研：OpenViking 官方 HTTP API（2026-12-26）

## 原始语义来源

- DeerFlow `builtin.json`（本地副本 `deerflow-enterprise/source/deer-flow/backend/packages/harness/deerflow/capabilities/builtin.json`）条目 `openviking`：`kind: mcp`，描述 “Organize long-term memory and reusable agent resources.”，来源指向 volcengine/OpenViking。
- G1 `connector-projects.md` 固定 `connector_id=deerflow.openviking`。

## 一手来源（OpenViking 官方文档 docs.openviking.ai）

1. HTTP API & SDK Conventions：<https://docs.openviking.ai/en/reference/api/overview>
   - 默认 base URL `http://localhost:1933`。
   - 认证头：`Authorization: Bearer <key>`（推荐，备选 `X-API-Key: <key>`）。
   - 响应包络：成功 `{"status":"ok","result":...}`；失败 `{"status":"error","error":{"code":"...","message":"..."}}`，错误码含 `INVALID_ARGUMENT`、`UNAUTHENTICATED`、`PERMISSION_DENIED`、`NOT_FOUND` 等。
2. Retrieval API：<https://docs.openviking.ai/en/reference/api/retrieval>
   - `POST /api/v1/search/search`，`mode="context"` 返回注入就绪的 `rendered` XML 上下文块、`entries[]`、`digest`、`stats`；参数含 `query`（必填）、`max_tokens`（64–32000，默认 1600）、`session_id`、`purpose`（`chat` 或 `coding` 六桶预设）等；`target_uri` 在 context 模式下会被 400 拒绝，故不发送。
   - SDK 对应 `client.search_context(query, ...)`。
3. Memory & Agent Evolution API：<https://docs.openviking.ai/en/reference/api/memory>
   - 长期记忆位于 `viking://user/{user_id}/memories/`，URI API 接受 home 别名 `viking://~/memories/`；记忆由 session commit 产生，也可以经 Content/Filesystem API 读、改、删。
4. Content API：<https://docs.openviking.ai/en/reference/api/content>
   - `POST /api/v1/content/write`，body `uri`、`content`、`mode`（`replace`/`append`/`create`）、`wait`（默认 false，true 等待语义/向量刷新）等；`uri` 为新文件时需文本扩展名（.md/.txt 等）。
   - 官方示例认证也可用 `Authorization: Bearer your-key`。

## 本 connector 的决定

- `search_context` 调用 `POST /api/v1/search/search`，固定 `mode="context"`；只透传 `query`、`max_tokens`、`session_id`、`purpose`，返回 rendered/digest/entries/stats。
- `add_memory` 调用 `POST /api/v1/content/write`，默认 `uri=viking://~/memories/notes/acps-connector.md`、`mode=append`、`wait=true`；允许自定义相对 `.md`/`.txt` 路径（含中文、空格等 UTF-8 文件名）与 replace 覆盖；拒绝绝对路径、`viking://` 注入、反斜杠、控制字符、空/`.`/`..` 段与非文本扩展名。
- 所有上游错误（HTTP 非 2xx、`status=error` 包络、非 JSON、网络失败、缺 token）都抛 `ConnectorUnavailableError`（`CAPABILITY_UNAVAILABLE`）。

## 不确定性与缺口

- 接口形状依据 2026-12 的官方文档（Retrieval / Content / Memory API）；较旧版本的 OpenViking server 可能未实现 `/api/v1/search/search` 的 context 模式或 `/api/v1/content/write` 的参数，部署前需对齐 server 版本。
- 未使用 OpenViking 的 session commit 提取流程（那是长期记忆自动提取的官方路径）；本 connector 的 `add_memory` 是显式写入用户 memories 目录，属于“管理长期记忆”的直接写路径。
- 只用本地 loopback fixture 做了契约测试；没有真实 OpenViking 服务/token，未做真实外部调用验证（G4 缺口）。
