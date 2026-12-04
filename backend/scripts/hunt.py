"""The whole round, for a schedule: collect tenders, let the AI judge new candidates, send Telegram alerts.

Usage (from the backend/ folder):
    python scripts/hunt.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from tenderhunt.db import get_engine, init_db  # noqa: E402
from tenderhunt.hunt import run_round  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request log would show the bot token in URLs
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        run_round(session)


if __name__ == "__main__":
    main()
