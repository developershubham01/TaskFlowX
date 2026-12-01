"""Opt-in real service tests; unit doubles do not establish deployment correctness."""

import os

import pytest

from app.core.config import Settings
from app.core.health import dependency_probes, readiness

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        os.getenv("TASKFLOWX_INTEGRATION") != "1", reason="Real services not enabled"
    ),
]


async def test_real_dependency_protocols():
    async with dependency_probes(Settings()) as probes:
        report = await readiness(probes, 5)
    assert report == {
        "status": "ready",
        "dependencies": {"postgresql": "up", "rabbitmq": "up", "redis": "up"},
    }
