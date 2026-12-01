"""Reproducible TaskFlowX Portfolio Diamond ETL Demonstration."""

from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def _http_json(
    base_url: str,
    method: str,
    path: str,
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
) -> object:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = Request(
        f"{base_url.rstrip('/')}{path}",
        data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
        method=method,
    )
    with urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run TaskFlowX portfolio diamond ETL demo.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Target API base URL")
    args = parser.parse_args()
    base_url: str = args.base_url

    suffix = uuid.uuid4().hex[:8]
    print(f"[1/6] Registering isolated demo user (portfolio-{suffix}@taskflowx.local)...")
    reg = _http_json(
        base_url,
        "POST",
        "/api/v1/auth/register",
        {
            "email": f"portfolio-{suffix}@taskflowx.local",
            "username": f"portfolio_{suffix}",
            "full_name": "Portfolio Demo User",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}

    print(f"[2/6] Creating isolated workspace (portfolio-ws-{suffix})...")
    ws = _http_json(
        base_url,
        "POST",
        "/api/v1/workspaces",
        {"name": f"Portfolio Demo WS {suffix}", "slug": f"portfolio-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    print("[3/6] Creating, validating, and publishing 5-node diamond ETL workflow...")
    spec = json.loads(
        (ROOT / "examples" / "portfolio_demo_workflow.json").read_text(encoding="utf-8")
    )
    wf = _http_json(
        base_url,
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"{spec['name']} ({suffix})",
            "description": spec["description"],
            "dag_definition": spec["dag_definition"],
            "publish": True,
        },
        headers=auth,
    )
    assert isinstance(wf, dict)
    print(f"      Workflow ID: {wf['id']} (version={wf.get('published_version_number', 1)})")

    print("[4/6] Triggering workflow run with idempotency key...")
    started = time.perf_counter()
    run = _http_json(
        base_url,
        "POST",
        f"/api/v1/workflows/{wf['id']}/runs",
        {"trigger_payload": {"source": "portfolio_demo", "run_tag": suffix}},
        headers={**auth, "Idempotency-Key": f"portfolio-demo-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])
    print(f"      WorkflowRun ID: {run_id}")

    final_run: dict[str, object] = {}
    for _ in range(90):
        time.sleep(0.5)
        raw = _http_json(base_url, "GET", f"/api/v1/runs/{run_id}", headers=auth)
        assert isinstance(raw, dict)
        final_run = raw
        if final_run.get("state") in {"SUCCEEDED", "FAILED", "CANCELLED"}:
            break
    elapsed = time.perf_counter() - started

    print(f"[5/6] Run finished: state={final_run.get('state')} in {elapsed:.2f}s")
    assert final_run.get("state") == "SUCCEEDED", (
        f"Unexpected final state: {final_run.get('state')}"
    )

    tasks = final_run.get("task_runs")
    assert isinstance(tasks, list)
    all_attempts = _http_json(base_url, "GET", f"/api/v1/runs/{run_id}/attempts", headers=auth)
    attempts_by_task: dict[str, list[dict[str, object]]] = {}
    if isinstance(all_attempts, list):
        for att in all_attempts:
            if isinstance(att, dict):
                tid = str(att.get("task_run_id", ""))
                attempts_by_task.setdefault(tid, []).append(att)

    print("\n--- Task Runs & Parallel Branches ---")
    for t in tasks:
        print(
            f"  - {t['node_key']:<18} state={t['state']:<10} attempts={t['attempt_count']} "
            f"started={t.get('started_at')} finished={t.get('finished_at')}"
        )
        for att in attempts_by_task.get(str(t["id"]), []):
            print(
                f"      attempt #{att.get('attempt_number')} worker={att.get('worker_id')} "
                f"state={att.get('state')} fence={att.get('fence_token')}"
            )
        if t["node_key"] == "generate_report":
            print(f"      final_report_payload={t.get('result_payload')}")

    logs = _http_json(base_url, "GET", f"/api/v1/runs/{run_id}/logs", headers=auth)
    assert isinstance(logs, list)
    print(f"\n[6/6] Execution logs recorded: {len(logs)} entries (showing first 8):")
    for entry in logs[:8]:
        print(
            f"  [{entry.get('level')}] {entry.get('task_node_key', 'run')}: {entry.get('message')}"
        )


if __name__ == "__main__":
    main()
