"""Authenticated WebSocket load test for TaskFlowX (10, 25, 50 concurrent connections)."""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

import httpx
import websockets


async def _single_ws_client(
    client: httpx.AsyncClient,
    ws_base: str,
    token: str,
    workspace_id: str,
    hold_seconds: float,
) -> dict[str, object]:
    t0 = time.perf_counter()
    ticket_res = await client.post(
        "/api/v1/ws/tickets",
        json={"scope": "workspace", "resource_id": workspace_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    if ticket_res.status_code not in (200, 201):
        return {"ok": False, "error": f"ticket_status_{ticket_res.status_code}"}
    ticket = ticket_res.json()["ticket"]
    url = f"{ws_base}/api/v1/ws/workspaces/{workspace_id}?ticket={ticket}"
    try:
        async with websockets.connect(url, open_timeout=10) as ws:
            connect_ms = (time.perf_counter() - t0) * 1000.0
            await asyncio.sleep(hold_seconds)
            if ws.close_code is not None:
                return {"ok": False, "error": f"closed_{ws.close_code}"}
            return {"ok": True, "connect_ms": round(connect_ms, 2)}
    except Exception as exc:
        return {"ok": False, "error": type(exc).__name__}


async def run_stage(
    client: httpx.AsyncClient,
    ws_base: str,
    token: str,
    workspace_id: str,
    concurrency: int,
    hold_seconds: float,
) -> dict[str, object]:
    results = await asyncio.gather(
        *[
            _single_ws_client(client, ws_base, token, workspace_id, hold_seconds)
            for _ in range(concurrency)
        ]
    )

    latencies = [float(r["connect_ms"]) for r in results if r.get("ok")]
    failures = [r for r in results if not r.get("ok")]
    latencies.sort()
    p50 = statistics.median(latencies) if latencies else None
    p95 = latencies[min(len(latencies) - 1, int(0.95 * len(latencies)))] if latencies else None
    return {
        "concurrency": concurrency,
        "succeeded": len(latencies),
        "failed": len(failures),
        "p50_connect_ms": round(p50, 2) if p50 is not None else None,
        "p95_connect_ms": round(p95, 2) if p95 is not None else None,
        "errors": sorted({str(r.get("error")) for r in failures})[:5],
    }


async def main_async(base_url: str) -> dict[str, object]:
    ws_base = base_url.replace("http://", "ws://").replace("https://", "wss://")
    stages = []
    async with httpx.AsyncClient(base_url=base_url, timeout=15.0) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@taskflowx.local", "password": "TaskFlowX-Dev-Only-ChangeMe!"},
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        ws_list = await client.get(
            "/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"}
        )
        ws_list.raise_for_status()
        workspace_id = ws_list.json()[0]["id"]
        for n in (10, 25, 50):
            stages.append(
                await run_stage(client, ws_base, token, workspace_id, n, hold_seconds=1.0)
            )
    return {"base_url": base_url, "stages": stages}


def main() -> None:
    parser = argparse.ArgumentParser(description="TaskFlowX WebSocket load test")
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    parser.add_argument("--out", default="reports/load_testing/ws_load_results.json")
    args = parser.parse_args()
    payload = asyncio.run(main_async(args.base_url))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
