"""Phase 08 Prometheus & Grafana Verification Demo."""

from __future__ import annotations

import base64
import json
from urllib.request import Request, urlopen


def _get_json(url: str, headers: dict[str, str] | None = None) -> object:
    req = Request(url, headers=headers or {}, method="GET")
    with urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    targets = _get_json("http://127.0.0.1:9090/api/v1/targets")
    assert isinstance(targets, dict)
    active = targets["data"]["activeTargets"]
    summary = [(t["labels"]["job"], t["health"]) for t in active]
    print("Prometheus active targets:")
    for job, health in summary:
        print(f"  - {job}: {health}")
    assert any(j == "taskflowx-worker" and h == "up" for j, h in summary)

    rules = _get_json("http://127.0.0.1:9090/api/v1/rules")
    assert isinstance(rules, dict)
    rule_count = sum(len(g["rules"]) for g in rules["data"]["groups"])
    print(f"Prometheus alert rules loaded: {rule_count}")

    creds = base64.b64encode(b"admin:taskflowx-dev-grafana").decode("ascii")
    gf_hdr = {"Authorization": f"Basic {creds}"}
    datasources = _get_json("http://127.0.0.1:3000/api/datasources", headers=gf_hdr)
    assert isinstance(datasources, list)
    print(f"Grafana datasources: {[d['name'] for d in datasources]}")

    dashboards = _get_json("http://127.0.0.1:3000/api/search?type=dash-db", headers=gf_hdr)
    assert isinstance(dashboards, list)
    print(f"Grafana provisioned dashboards ({len(dashboards)}):")
    for d in dashboards:
        print(f"  - {d['title']} (uid={d['uid']})")


if __name__ == "__main__":
    main()
