# Secure Task Registry

Only allowlisted Python handlers in `backend/app/worker/registry.py` may execute. Arbitrary Python uploads, `eval`, `exec`, shell commands, and unrestricted network/filesystem access are prohibited.

## Built-in Registered Tasks

| Task Type | Aliases | Mode | Purpose |
|---|---|---|---|
| `demo.generate_records` | `generate_data`, `demo.extract` | `async` | Generates bounded deterministic demo records + checksum |
| `demo.validate_records` | `validate_records` | `async` | Validates upstream records against `min_value` |
| `demo.transform_records` | `transform_records`, `demo.transform` | `async` | Scales values and normalizes tags from upstream records |
| `demo.aggregate_store` | `aggregate_store`, `demo.load`, `demo.store` | `async` | Aggregates validated/transformed upstream outputs |
| `demo.generate_report` | `generate_report` | `async` | Summarizes upstream aggregation metrics |
| `demo.sleep_task` | `sleep_task` | `async` | Bounded async sleep for parallel/timeout/recovery tests |
| `demo.deterministic_failure_demo` | `deterministic_failure_demo`, `demo.fetch` | `async` | Fails until `fail_until_attempt` or raises `NonRetryableTaskError` |
| `analytics.calculate_statistics` | `calculate_statistics` | `process` | CPU-bound mean/median/stdev in `ProcessPoolExecutor` |
