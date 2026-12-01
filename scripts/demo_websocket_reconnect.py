"""Phase 08 WebSocket Reconnect & Cursor Recovery Demo."""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path
from urllib.request import Request, urlopen

import websockets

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


async def _main() -> None:
    suffix = uuid.uuid4().hex[:8]
    reg = _http_json(
        "POST",
        "/api/v1/auth/register",
        {
            "email": f"wsrec-{suffix}@taskflowx.local",
            "username": f"wsrec_{suffix}",
            "full_name": "WS Reconnect",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}
    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"WS Rec {suffix}", "slug": f"ws-rec-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    diamond = json.loads((ROOT / "examples" / "diamond_workflow.json").read_text(encoding="utf-8"))
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"WS Rec WF {suffix}",
            "dag_definition": diamond["dag_definition"],
            "publish": True,
        },
        headers=auth,
    )
    assert isinstance(wf, dict)
    run = _http_json(
        "POST",
        f"/api/v1/workflows/{wf['id']}/runs",
        {"trigger_payload": {}},
        headers={**auth, "Idempotency-Key": f"wsrec-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])

    # Connect 1: read first event, then disconnect
    t1 = _http_json(
        "POST", "/api/v1/ws/tickets", {"scope": "run", "resource_id": run_id}, headers=auth
    )
    assert isinstance(t1, dict)
    last_seq = 0
    async with websockets.connect(
        f"ws://127.0.0.1:8000/api/v1/ws/runs/{run_id}?ticket={t1['ticket']}&after_seq=0"
    ) as conn1:
        first_ev = json.loads(await asyncio.wait_for(conn1.recv(), timeout=5.0))
        last_seq = int(first_ev["sequence"])
        print(f"Connection 1 received seq={last_seq} ({first_ev['event_type']}), disconnecting...")

    await asyncio.sleep(3.0)

    # Reconnect with after_seq=last_seq and recover all missed events
    t2 = _http_json(
        "POST", "/api/v1/ws/tickets", {"scope": "run", "resource_id": run_id}, headers=auth
    )
    assert isinstance(t2, dict)
    recovered: list[int] = []
    async with websockets.connect(
        f"ws://127.0.0.1:8000/api/v1/ws/runs/{run_id}?ticket={t2['ticket']}&after_seq={last_seq}"
    ) as conn2:
        for _ in range(30):
            try:
                raw = await asyncio.wait_for(conn2.recv(), timeout=4.0)
            except TimeoutError:
                break
            ev = json.loads(raw)
            if ev.get("type") == "ping":
                continue
            recovered.append(int(ev["sequence"]))
            if ev["event_type"] == "workflow.completed":
                break

    print(f"Connection 2 recovered missed sequences after {last_seq}: {recovered}")
    assert recovered and all(s > last_seq for s in recovered)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
