"""Generate local persistent keys without printing secrets or overwriting them."""

from pathlib import Path
import secrets
from cryptography.fernet import Fernet

if __name__ == "__main__":
    destination = Path(".env")
    with destination.open("x", encoding="utf-8") as target:
        target.write(
            "POSTGRES_PASSWORD="
            + secrets.token_hex(24)
            + "\nPFA_DATA_KEY="
            + Fernet.generate_key().decode()
            + "\n"
        )
    print(
        "Created .env. Preserve this key securely; losing it makes journal data unreadable."
    )
