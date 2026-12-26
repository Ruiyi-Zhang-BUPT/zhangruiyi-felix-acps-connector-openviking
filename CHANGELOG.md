# Changelog

## 0.1.0 - 2026-12-26

- Initial ACPs-R v0.2 external connector project for `deerflow.openviking` (independent repo, R-05).
- Capabilities: `deerflow.openviking.search_context`, `deerflow.openviking.add_memory`.
- Native provider REST/local engine implementation; no MCP/A2A transport, no third-party runtime dependency.
- Loopback HTTP fixture tests for success, upstream error, missing credentials / unavailable, and input validation.
- Validated with `acps-refactored` runtime loader `load_manifests`.
