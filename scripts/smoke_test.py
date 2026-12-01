"""Check the real running API. No workflow execution exists in Phase 03."""

import argparse
import json
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()
    try:
        for path, expected in [("/health/live", "alive"), ("/health/ready", "ready")]:
            with urlopen(args.base_url.rstrip("/") + path, timeout=6) as response:
                data = json.load(response)
            if data.get("status") != expected:
                raise SystemExit(f"FAIL {path}: expected {expected}")
            print(f"PASS {path}: {expected}")
    except (HTTPError, URLError, TimeoutError, ValueError):
        raise SystemExit(
            "Health smoke check failed; inspect service status and local logs."
        ) from None


if __name__ == "__main__":
    main()
