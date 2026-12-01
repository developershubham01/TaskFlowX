"""Fail clearly when a future-phase process is invoked."""

import sys
from typing import NoReturn


def unavailable(service: str, phase: str) -> NoReturn:
    print(f"{service} is not implemented in Phase 03. See docs/{phase}.", file=sys.stderr)
    raise SystemExit(2)
