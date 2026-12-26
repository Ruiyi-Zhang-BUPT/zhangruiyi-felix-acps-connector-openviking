# 01: 长期记忆上下文检索纵切（search_context）

**What to build:** 建立独立 connector 与 manifest，实现 `deerflow.openviking.search_context`：`POST /api/v1/search/search`（`mode=context`），校验包络并返回 rendered/entries/stats。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] manifest 通过 acps-refactored `load_manifests`；capabilities 与 manifest 一致。
- [x] fixture 断言 `POST /api/v1/search/search`、`Authorization: Bearer`、body 的 query/mode/max_tokens 及可选 session_id/purpose。
- [x] 成功返回 rendered/digest/entries/stats；HTTP 错误、`status=error`、畸形包络、缺 token、不可达均为 `CAPABILITY_UNAVAILABLE`。
- [x] 输入校验覆盖空白 query、max_tokens 越界/非整数/布尔、非法 purpose、未知字段（含 target_uri 不被发送）。
