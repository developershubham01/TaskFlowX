"""Automated worker scaling benchmark (1, 2, 3 workers) against the Docker Compose stack."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import time
import uuid
from pathlib import Path

import httpx


def _docker_scale(docker_exe: str, workers: int) -> None:
    subprocess.run(
        [docker_exe, "compose", "up", "-d", "--scale", f"worker={workers}", "worker"],
        check=True,
        capture_output=True,
    )
    # Wait briefly for worker heartbeats to register
    time.sleep(6)


def _create_benchmark_workflow(client: httpx.Client, token: str, ws_id: str) -> str:
    suffix = uuid.uuid4().hex[:6]
    nodes = [
        {
            "node_key": "seed",
            "display_name": "Seed",
            "task_type": "demo.generate_records",
            "priority": "HIGH",
            "config": {"record_count": 200},
            "position_x": 0,
            "position_y": 150,
        }
    ]
    edges = []
    for i in range(4):
        k = f"branch_{i}"
        nodes.append(
            {
                "node_key": k,
                "display_name": f"Branch {i}",
                "task_type": "demo.transform_records",
                "priority": "NORMAL",
                "config": {},
                "position_x": 250,
                "position_y": i * 90,
            }
        )
        edges.append({"upstream_node_key": "seed", "downstream_node_key": k})
        edges.append({"upstream_node_key": k, "downstream_node_key": "sink"})

    nodes.append(
        {
            "node_key": "sink",
            "display_name": "Sink",
            "task_type": "demo.aggregate_store",
            "priority": "NORMAL",
            "config": {},
            "position_x": 500,
            "position_y": 150,
        }
    )

    wf_res = client.post(
        f"/api/v1/workspaces/{ws_id}/workflows",
        json={
            "name": f"Scaling Bench {suffix}",
            "description": "Parallel fan-out benchmark",
            "dag_definition": {"nodes": nodes, "edges": edges},
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    wf_res.raise_for_status()
    wf_id = wf_res.json()["id"]
    pub_res = client.post(
        f"/api/v1/workflows/{wf_id}/publish",
        headers={"Authorization": f"Bearer {token}"},
    )
    pub_res.raise_for_status()
    return wf_id


def run_benchmark(base_url: str, docker_exe: str, out_dir: Path) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    with httpx.Client(base_url=base_url, timeout=20.0) as client:
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@taskflowx.local", "password": "TaskFlowX-Dev-Only-ChangeMe!"},
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        ws_id = client.get(
            "/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}
        ).json()[0]["id"]
        wf_id = _create_benchmark_workflow(client, token, ws_id)

        try:
            for workers in (1, 2, 3):
                _docker_scale(docker_exe, workers)
                t0 = time.perf_counter()
                run_ids = []
                for _ in range(3):
                    r = client.post(
                        f"/api/v1/workflows/{wf_id}/runs",
                        json={},
                        headers={
                            "Authorization": f"Bearer {token}",
                            "Idempotency-Key": uuid.uuid4().hex,
                        },
                    )
                    r.raise_for_status()
                    run_ids.append(r.json()["id"])

                terminal = {"SUCCEEDED", "FAILED", "CANCELLED"}
                failed = 0
                while True:
                    states = []
                    for rid in run_ids:
                        st = client.get(
                            f"/api/v1/runs/{rid}",
                            headers={"Authorization": f"Bearer {token}"},
                        ).json()["state"]
                        states.append(st)
                    if all(s in terminal for s in states):
                        failed = sum(1 for s in states if s != "SUCCEEDED")
                        break
                    time.sleep(0.5)

                elapsed = round(time.perf_counter() - t0, 2)
                total_tasks = 3 * 6  # 3 runs * 6 nodes
                results.append(
                    {
                        "workers": workers,
                        "runs": 3,
                        "total_tasks": total_tasks,
                        "elapsed_seconds": elapsed,
                        "tasks_per_second": round(total_tasks / max(elapsed, 0.01), 2),
                        "failed_runs": failed,
                    }
                )
        finally:
            _docker_scale(docker_exe, 3)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "worker_scaling.json").write_text(json.dumps(results, indent=2))
    with (out_dir / "worker_scaling.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        writer.writeheader()
        writer.writerows(results)
    print(json.dumps(results, indent=2))
    return results


def main() -> None:
    default_docker = os.path.expandvars(
        r"%LOCALAPPDATA%\Programs\DockerDesktop\resources\bin\docker.exe"
    )
    parser = argparse.ArgumentParser(description="TaskFlowX worker scaling benchmark")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--docker-exe", default=default_docker)
    parser.add_argument("--out-dir", default="reports/benchmarks")
    args = parser.parse_args()
    run_benchmark(args.base_url, args.docker_exe, Path(args.out_dir))


if __name__ == "__main__":
    main()
