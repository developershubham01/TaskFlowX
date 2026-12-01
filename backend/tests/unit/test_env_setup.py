import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_local_env_setup_generates_unique_credentials_without_overwrite(tmp_path):
    script = tmp_path / "scripts" / "init_env.py"
    script.parent.mkdir()
    script.write_bytes((ROOT / "scripts" / "init_env.py").read_bytes())
    (tmp_path / ".env.example").write_bytes((ROOT / ".env.example").read_bytes())
    first = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, timeout=10
    )
    assert first.returncode == 0
    content = (tmp_path / ".env").read_text()
    values = dict(
        line.split("=", 1) for line in content.splitlines() if line and not line.startswith("#")
    )
    assert len(values["POSTGRES_PASSWORD"]) == 48
    assert values["POSTGRES_PASSWORD"] != values["RABBITMQ_DEFAULT_PASS"]
    assert values["POSTGRES_PASSWORD"] in values["TASKFLOWX_DATABASE_URL"]
    assert values["POSTGRES_PASSWORD"] not in first.stdout + first.stderr
    second = subprocess.run(
        [sys.executable, str(script)], capture_output=True, text=True, timeout=10
    )
    assert second.returncode != 0
    assert (tmp_path / ".env").read_text() == content
