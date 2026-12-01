"""Event loops compatible with Psycopg's asynchronous PostgreSQL driver."""

import asyncio
import sys


def create_event_loop() -> asyncio.AbstractEventLoop:
    """Use a selector on Windows; keep the platform default elsewhere."""
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()
