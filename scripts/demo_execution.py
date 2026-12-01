"""Phase 07 End-to-End Diamond ETL Execution Demo against live Docker services."""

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
            "email": f"e2e-{suffix}@taskflowx.local",
            "username": f"e2e_{suffix}",
            "full_name": "E2E Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}

    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"E2E WS {suffix}", "slug": f"e2e-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    diamond = json.loads((ROOT / "examples" / "diamond_workflow.json").read_text(encoding="utf-8"))
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"E2E Diamond {suffix}",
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
        {"trigger_payload": {"mode": "e2e_demo"}},
        headers={**auth, "Idempotency-Key": f"e2e-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])
    print(f"Triggered WorkflowRun {run_id}")

    final_run: dict[str, object] = {}
    for _ in range(60):
        time.sleep(0.5)
        raw = _http_json("GET", f"/api/v1/runs/{run_id}", headers=auth)
        assert isinstance(raw, dict)
        final_run = raw
        if final_run["state"] in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            break

    print(f"Final WorkflowRun state: {final_run.get('state')}")
    assert final_run.get("state") == "SUCCEEDED"
    tasks = final_run.get("task_runs")
    assert isinstance(tasks, list)
    for t in tasks:
        print(f"  - {t['node_key']}: {t['state']} (attempts={t['attempt_count']})")
        if t["node_key"] == "generate_report":
            print(f"    Report output: {t['result_payload']}")

    logs = _http_json("GET", f"/api/v1/runs/{run_id}/logs", headers=auth)
    assert isinstance(logs, list)
    print(f"Total durable execution logs recorded: {len(logs)}")


if __name__ == "__main__":
    main()
