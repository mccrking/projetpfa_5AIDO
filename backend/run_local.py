"""Run against local Docker PostgreSQL, optionally using existing local AI weights."""

import argparse
import os
from pathlib import Path
from dotenv import dotenv_values
import uvicorn

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--ai-source", type=Path)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--port", type=int, default=8001)
    args = parser.parse_args()
    private = dotenv_values(".env")
    if not private.get("PFA_DATA_KEY") or not private.get("POSTGRES_PASSWORD"):
        parser.error("Generate the private .env from the repository root first")
    os.environ.setdefault("PFA_DATA_KEY", private["PFA_DATA_KEY"])
    os.environ.setdefault(
        "PFA_DATABASE_URL",
        f"postgresql+psycopg://ressenti:{private['POSTGRES_PASSWORD']}@127.0.0.1:54329/ressenti",
    )
    if args.ai_source:
        os.environ["PFA_ENABLE_AI"] = "true"
        os.environ["PFA_AI_MODULE_ROOT"] = str(args.ai_source.resolve())
        os.environ["PFA_AI_DEVICE"] = args.device
    uvicorn.run(
        "backend.app.main:create_app",
        factory=True,
        host="127.0.0.1",
        port=args.port,
        access_log=False,
    )
