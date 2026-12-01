"""Exercise async tests on the same supported event loop as the API."""

from app.core.event_loop import create_event_loop


def pytest_asyncio_loop_factories():
    return {"taskflowx": create_event_loop}
