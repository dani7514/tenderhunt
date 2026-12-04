"""Collect new tenders from every source into the database. Run on a schedule (e.g. every few hours).

Usage (from the backend/ folder):
    python scripts/fetch_tenders.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from tenderhunt.config import get_settings  # noqa: E402
from tenderhunt.db import get_engine, init_db  # noqa: E402
from tenderhunt.ingest import store  # noqa: E402
from tenderhunt.sources import worldbank  # noqa: E402


def main() -> None:
    settings = get_settings()
    engine = get_engine()
    init_db(engine)
    since = worldbank.default_since(settings.fetch_days)
    with Session(engine) as session:
        counts = store(session, worldbank.fetch(settings.country, since=since))
    print(f"worldbank ({settings.country}, since {since}): {counts}")


if __name__ == "__main__":
    main()
