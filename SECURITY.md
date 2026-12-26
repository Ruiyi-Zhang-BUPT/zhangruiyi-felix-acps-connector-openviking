# Security

- Report vulnerabilities via a private GitHub security advisory on https://github.com/Ruiyi-Zhang-BUPT/zhangruiyi-felix-acps-connector-openviking.
- Credentials are read from the connector process environment only; they are never embedded in manifests, logs or error messages.
- The connector never reads or writes consent/audit state; the ACPs-R runtime is the policy decision point.
- Missing credentials or upstream failures fail closed (`ConnectorUnavailableError`, `CAPABILITY_UNAVAILABLE`).
