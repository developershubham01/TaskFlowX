"""Phase 08 Event Replay, Snapshot & Filtered Log Streaming Demo."""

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
            "email": f"rep-{suffix}@taskflowx.local",
            "username": f"rep_{suffix}",
            "full_name": "Replay Demo",
            "password": "DemoPassword123!",
        },
    )
    assert isinstance(reg, dict)
    auth = {"Authorization": f"Bearer {reg['access_token']}"}
    ws = _http_json(
        "POST",
        "/api/v1/workspaces",
        {"name": f"Rep WS {suffix}", "slug": f"rep-ws-{suffix}"},
        headers=auth,
    )
    assert isinstance(ws, dict)

    diamond = json.loads((ROOT / "examples" / "diamond_workflow.json").read_text(encoding="utf-8"))
    wf = _http_json(
        "POST",
        f"/api/v1/workspaces/{ws['id']}/workflows",
        {
            "name": f"Rep WF {suffix}",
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
        headers={**auth, "Idempotency-Key": f"rep-{suffix}"},
    )
    assert isinstance(run, dict)
    run_id = str(run["id"])

    for _ in range(40):
        time.sleep(0.5)
        snap = _http_json("GET", f"/api/v1/runs/{run_id}/snapshot", headers=auth)
        assert isinstance(snap, dict)
        if snap["run"]["state"] == "SUCCEEDED":
            print(f"Snapshot: state=SUCCEEDED, last_event_seq={snap['last_event_seq']}")
            break

    events = _http_json("GET", f"/api/v1/runs/{run_id}/events?after_seq=0", headers=auth)
    assert isinstance(events, dict)
    print(f"Replayed {len(events['events'])} ordered events (last_seq={events['last_seq']})")

    logs = _http_json("GET", f"/api/v1/runs/{run_id}/logs?level=INFO", headers=auth)
    assert isinstance(logs, list)
    print(f"Filtered INFO logs count: {len(logs)}")


if __name__ == "__main__":
    main()
