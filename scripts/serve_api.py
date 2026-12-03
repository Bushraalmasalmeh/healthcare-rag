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

import uvicorn

from healthcare_rag import config
from healthcare_rag.api import create_app


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=config.API_HOST,
                        help="default 127.0.0.1 (this computer only); 0.0.0.0 exposes it to your network")
    parser.add_argument("--port", type=int, default=config.API_PORT)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING)
    if args.host not in ("127.0.0.1", "localhost") and not config.API_KEY:
        print("Warning: the API is reachable from other computers and API_KEY is not set in .env.")
    uvicorn.run(create_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
