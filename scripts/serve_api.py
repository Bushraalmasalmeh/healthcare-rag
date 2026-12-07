"""Start the HTTP API.

Usage (from the project root, venv activated, Ollama running):
    python scripts/serve_api.py                  # http://127.0.0.1:8000, docs at /docs
    python scripts/serve_api.py --port 9000

Example request (PowerShell):
    Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/ask -ContentType "application/json" `
        -Body '{"question": "What is the A1C goal for people with diabetes?"}'
"""
import argparse
import logging
from pathlib import Path

import uvicorn

from healthcare_rag import config
from healthcare_rag.api import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=config.API_HOST,
                        help="default 127.0.0.1 (this computer only); 0.0.0.0 exposes it to your network")
    parser.add_argument("--port", type=int, default=config.API_PORT)
    parser.add_argument("--accounts-db", default=str(config.ACCOUNTS_DB), help="where staff accounts are kept (SQLite file)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if args.host not in ("127.0.0.1", "localhost") and not config.API_KEY:
        print("Warning: the API is reachable from other computers and API_KEY is not set in .env.")
    app = create_app(accounts_db=Path(args.accounts_db) if config.ACCOUNTS_ENABLED else None)
    accounts = app.state.accounts
    first_file = Path(args.accounts_db).parent / config.FIRST_ADMIN_FILE.name
    if accounts is not None and (code := accounts.first_admin_invite()):
        # Nobody has an account yet: leave a one-time admin invite code in a local file (not in git).
        first_file.write_text(
            f"First admin invite code for Marjaa: {code}\n"
            "Open the web page, choose 'Join with invite code' and enter it. It works once.\n", encoding="utf-8")
        print(f"No accounts yet. The first admin invite code is in {first_file}")
    elif first_file.exists():
        first_file.unlink()
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
