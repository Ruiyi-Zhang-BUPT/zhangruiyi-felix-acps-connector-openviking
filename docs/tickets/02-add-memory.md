# 02: 长期记忆写入纵切（add_memory）

**What to build:** 新增 `deerflow.openviking.add_memory`：`POST /api/v1/content/write` 把文本写入 `viking://~/memories/<path>`，默认 append + wait=true，支持自定义 .md/.txt 路径与 replace。

**Blocked by:** 01-search-context

**Status:** done

- [x] manifest 与 capabilities 同步为 2 个能力，loader 再次通过。
- [x] fixture 断言默认 URI `viking://~/memories/notes/acps-connector.md`、mode=append、wait=true；自定义路径与 replace 正确映射。
- [x] 路径安全校验拒绝绝对路径、`viking://` scheme、`..` 段、反斜杠、控制字符、非 .md/.txt 扩展名；允许中文与空格文件名。
- [x] 错误路径保持 `CAPABILITY_UNAVAILABLE` 且错误消息不含 token。
