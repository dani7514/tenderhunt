"""The whole round, for a schedule: collect tenders, let the AI judge new candidates, send Telegram alerts.

Usage (from the backend/ folder):
    python scripts/hunt.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from tenderhunt.config import get_settings  # noqa: E402
from tenderhunt.db import get_engine, init_db  # noqa: E402
from tenderhunt.ingest import store  # noqa: E402
from tenderhunt.matching import gemini_judge, match_company  # noqa: E402
from tenderhunt.models import Company  # noqa: E402
from tenderhunt.sources import worldbank  # noqa: E402
from tenderhunt.telegram import send_alerts, telegram_bot  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    settings = get_settings()
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        since = worldbank.default_since(settings.fetch_days)
        logging.info("Tenders: %s", store(session, worldbank.fetch(settings.country, since=since)))

        judge = gemini_judge()
        if judge is None:
            logging.warning("No GEMINI_API_KEY: skipping AI matching")
        else:
            for company in session.scalars(select(Company).order_by(Company.created_at)).all():
                logging.info("Matching %s: %s", company.id, match_company(session, company, judge, limit=settings.judge_limit))

        bot = telegram_bot()
        if bot is None:
            logging.warning("No TELEGRAM_BOT_TOKEN: skipping alerts")
        else:
            logging.info("Alerts: %s", send_alerts(session, bot, per_company=settings.alerts_per_run))


if __name__ == "__main__":
    main()
