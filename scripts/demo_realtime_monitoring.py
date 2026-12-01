"""Phase 08 Real-Time WebSocket Monitoring Demo against live Docker services."""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError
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
            "email": f"wsdemo-{suffix}@taskflowx.local",
            "username": f"wsdemo_{suffix}",
            "full_name": "WS Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}

    outsider = _http_json(
        "POST",
        "/api/v1/auth/register",
        {
            "email": f"wsout-{suffix}@taskflowx.local",
            "username": f"wsout_{suffix}",
            "full_name": "WS Outsider",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(outsider, dict)
    outsider_auth = {"Authorization": f"Bearer {outsider['access_token']}"}

    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"WS Demo {suffix}", "slug": f"ws-demo-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    # Confirm unauthorized workspace ticket is rejected
    try:
        _http_json(
            "POST",
            "/api/v1/ws/tickets",
            {"scope": "workspace", "resource_id": ws["id"]},
            headers=outsider_auth,
        )
        raise AssertionError("Expected 403 for unauthorized workspace ticket")
    except HTTPError as exc:
        assert exc.code == 403
        print("Verified unauthorized workspace WS ticket rejected with HTTP 403")

    diamond = json.loads((ROOT / "examples" / "diamond_workflow.json").read_text(encoding="utf-8"))
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"WS Diamond {suffix}",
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
        {"trigger_payload": {"demo": "ws"}},
        headers={**auth, "Idempotency-Key": f"ws-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])

    tkt = _http_json(
        "POST",
        "/api/v1/ws/tickets",
        {"scope": "run", "resource_id": run_id},
        headers=auth,
    )
    assert isinstance(tkt, dict)
    ws_url = f"ws://127.0.0.1:8000/api/v1/ws/runs/{run_id}?ticket={tkt['ticket']}&after_seq=0"

    seen_types: list[str] = []
    async with websockets.connect(ws_url) as conn:
        for _ in range(30):
            raw = await asyncio.wait_for(conn.recv(), timeout=10.0)
            ev = json.loads(raw)
            if ev.get("type") == "ping":
                continue
            etype = str(ev["event_type"])
            seen_types.append(f"{ev['sequence']}:{etype}")
            if etype == "workflow.completed":
                break

    print("Live WebSocket events received:", seen_types)
    assert any("workflow.completed" in s for s in seen_types)


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
