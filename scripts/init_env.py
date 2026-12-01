"""Create local credentials once, without printing them or overwriting an existing .env."""

import secrets
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    postgres_password = secrets.token_hex(24)
    rabbit_password = secrets.token_hex(24)
    jwt_secret = secrets.token_hex(32)
    values = {
        "POSTGRES_PASSWORD": postgres_password,
        "RABBITMQ_DEFAULT_PASS": rabbit_password,
        "TASKFLOWX_DATABASE_URL": (
            f"postgresql+psycopg://taskflowx:{postgres_password}@127.0.0.1:5432/taskflowx"
        ),
        "TASKFLOWX_RABBITMQ_URL": f"amqp://taskflowx:{rabbit_password}@127.0.0.1:5672/",
        "TASKFLOWX_JWT_SECRET_KEY": jwt_secret,
    }
    lines = (root / ".env.example").read_text(encoding="utf-8").splitlines()
    content = (
        "\n".join(
            f"{line.split('=', 1)[0]}={values[line.split('=', 1)[0]]}"
            if "=" in line and line.split("=", 1)[0] in values
            else line
            for line in lines
        )
        + "\n"
    )
    try:
        with (root / ".env").open("x", encoding="utf-8") as destination:
            destination.write(content)
        (root / ".env").chmod(0o600)
    except FileExistsError:
        raise SystemExit(".env already exists; preserved existing credentials.") from None
    print("Created .env for local development. Do not commit or share it.")


if __name__ == "__main__":
    main()
