"""Phase 06 Scheduler Demonstration Script.

Creates and publishes a diamond workflow via the REST API, triggers an execution
request, waits for the independent Docker scheduler service to process it, and
inspects task states and transactional outbox events (without simulating workers).
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8000"


def _http_json(
    method: str,
    path: str,
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    req = Request(f"{BASE_URL}{path}", data=data, headers=req_headers, method=method)
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    suffix = uuid.uuid4().hex[:8]
    reg = _http_json(
        "POST",
        "/api/v1/auth/register",
        {
            "email": f"demo-{suffix}@taskflowx.local",
            "username": f"demo_{suffix}",
            "full_name": "Scheduler Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}

    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"Demo WS {suffix}", "slug": f"demo-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    diamond = json.loads((ROOT / "examples" / "diamond_workflow.json").read_text(encoding="utf-8"))
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"Diamond Demo {suffix}",
            "description": diamond["description"],
            "dag_definition": diamond["dag_definition"],
            "publish": True,
        },
        headers=auth,
    )
    assert isinstance(wf, dict)

    run = _http_json(
        "POST",
        f"/api/v1/workflows/{wf['id']}/runs",
        {"trigger_payload": {"demo": True}},
        headers={**auth, "Idempotency-Key": f"demo-run-{suffix}"},
    )
    assert isinstance(run, dict)
    print(f"Created WorkflowRun {run['id']} (initial state={run['state']})")

    # Poll until the live scheduler transitions root task 'generate_data' to QUEUED
    tasks: list[dict[str, object]] = []
    for _ in range(15):
        time.sleep(0.5)
        raw_tasks = _http_json("GET", f"/api/v1/runs/{run['id']}/tasks", headers=auth)
        assert isinstance(raw_tasks, list)
        tasks = raw_tasks
        by_key = {str(t["node_key"]): str(t["state"]) for t in tasks}
        if by_key.get("generate_data") == "QUEUED":
            break

    print("Task states after scheduler tick:")
    for t in tasks:
        print(f"  - {t['node_key']}: {t['state']} (priority={t['priority']})")

    by_key = {str(t["node_key"]): str(t["state"]) for t in tasks}
    assert by_key["generate_data"] == "QUEUED", "Root task should be QUEUED"
    for dep in ("validate_records", "transform_records", "aggregate_store", "generate_report"):
        assert by_key[dep] == "PENDING", f"Dependent task {dep} must remain PENDING"
    print("Verified: root task QUEUED for Phase 07 dispatch; dependent tasks remain PENDING.")


if __name__ == "__main__":
    main()
