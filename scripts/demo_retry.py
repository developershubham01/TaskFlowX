"""Phase 07 Retry Demo: failure on attempt 1, automatic retry, success on attempt 2."""

from __future__ import annotations

import json
import time
import uuid
from urllib.request import Request, urlopen

BASE_URL = "http://127.0.0.1:8000"


def _http_json(
    method: str,
    path: str,
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(
        f"{BASE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
        method=method,
    )
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    reg = _http_json(
        "POST",
        "/api/v1/auth/register",
        {
            "email": f"ret-{suffix}@taskflowx.local",
            "username": f"ret_{suffix}",
            "full_name": "Retry Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}
    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"Ret WS {suffix}", "slug": f"ret-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"Retry Demo {suffix}",
            "publish": True,
            "dag_definition": {
                "nodes": [
                    {
                        "node_key": "flaky_step",
                        "display_name": "Flaky Step",
                        "task_type": "demo.deterministic_failure_demo",
                        "max_attempts": 3,
                        "retry_backoff_seconds": 1,
                        "config": {"fail_until_attempt": 1},
                    }
                ],
                "edges": [],
            },
        },
        headers=auth,
    )
    assert isinstance(wf, dict)

    run = _http_json(
        "POST",
        f"/api/v1/workflows/{wf['id']}/runs",
        {"trigger_payload": {}},
        headers={**auth, "Idempotency-Key": f"ret-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])

    final_run: dict[str, object] = {}
    for _ in range(60):
        time.sleep(0.5)
        raw = _http_json("GET", f"/api/v1/runs/{run_id}", headers=auth)
        assert isinstance(raw, dict)
        final_run = raw
        if final_run["state"] in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            break

    assert final_run.get("state") == "SUCCEEDED"
    tasks = final_run.get("task_runs")
    assert isinstance(tasks, list)
    tr = tasks[0]
    print(
        f"Retry demo succeeded: node={tr['node_key']}, attempts={tr['attempt_count']}, "
        f"result={tr['result_payload']}"
    )


if __name__ == "__main__":
    main()
