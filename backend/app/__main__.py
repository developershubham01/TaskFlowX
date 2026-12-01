"""Start the local API with platform-compatible I/O and the project environment."""

import argparse
from pathlib import Path

import uvicorn


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the TaskFlowX API")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()
    env_file = Path(__file__).resolve().parents[2] / ".env"
    uvicorn.run(
        "app.main:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
        loop="app.core.event_loop:create_event_loop",
        env_file=str(env_file) if env_file.is_file() else None,
        access_log=False,
        proxy_headers=False,
    )


if __name__ == "__main__":
    main()
