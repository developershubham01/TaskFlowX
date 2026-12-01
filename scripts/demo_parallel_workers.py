"""Phase 07 Parallel Workers Demo: distributes 4 parallel tasks across scaled worker replicas."""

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
            "email": f"par-{suffix}@taskflowx.local",
            "username": f"par_{suffix}",
            "full_name": "Parallel Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}
    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"Par WS {suffix}", "slug": f"par-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    nodes = [
        {
            "node_key": f"branch_{i}",
            "display_name": f"Branch {i}",
            "task_type": "demo.sleep_task",
            "config": {"seconds": 1.0, "label": f"b{i}"},
        }
        for i in range(4)
    ]
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"Parallel 4x {suffix}",
            "dag_definition": {"nodes": nodes, "edges": []},
            "publish": True,
        },
        headers=auth,
    )
    assert isinstance(wf, dict)

    run = _http_json(
        "POST",
        f"/api/v1/workflows/{wf['id']}/runs",
        {"trigger_payload": {}},
        headers={**auth, "Idempotency-Key": f"par-{suffix}"},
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
    workers_seen: set[str] = set()
    for t in tasks:
        wid = str((t.get("result_payload") or {}).get("worker_id"))
        workers_seen.add(wid)
        print(
            f"  - {t['node_key']}: worker={wid}, "
            f"started={t['started_at']}, finished={t['finished_at']}"
        )
    print(f"Distinct workers observed: {sorted(workers_seen)}")


if __name__ == "__main__":
    main()
