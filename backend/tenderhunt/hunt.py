"""One whole round: collect tenders, let the AI judge new candidates, send Telegram alerts."""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from tenderhunt.config import get_settings
from tenderhunt.ingest import store
from tenderhunt.matching import gemini_judge, match_company
from tenderhunt.models import Company
from tenderhunt.sources import worldbank
from tenderhunt.telegram import send_alerts, telegram_bot

log = logging.getLogger(__name__)


def run_round(session: Session) -> dict:
    settings = get_settings()
    summary: dict = {}
    since = worldbank.default_since(settings.fetch_days)
    try:
        summary["tenders"] = store(session, worldbank.fetch(settings.country, since=since))
    except Exception as error:  # noqa: BLE001  (a source being down must not stop alerts)
        session.rollback()
        log.warning("World Bank fetch failed: %s", error)
        summary["tenders"] = {"error": type(error).__name__}
    log.info("Tenders: %s", summary["tenders"])

    judge = gemini_judge()
    if judge is None:
        log.warning("No GEMINI_API_KEY: skipping AI matching")
    else:
        judged = 0
        for company in session.scalars(select(Company).order_by(Company.created_at)).all():
            judged += match_company(session, company, judge, limit=settings.judge_limit)["judged"]
        summary["judged"] = judged
        log.info("Judged: %s", judged)

    bot = telegram_bot()
    if bot is None:
        log.warning("No TELEGRAM_BOT_TOKEN: skipping alerts")
    else:
        summary["alerts"] = send_alerts(session, bot, per_company=settings.alerts_per_run)
        log.info("Alerts: %s", summary["alerts"])
    return summary
