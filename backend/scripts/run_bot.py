"""Run the Telegram bot locally by long polling (once deployed, the webhook is used instead).

Usage (from the backend/ folder):
    python scripts/run_bot.py
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.orm import Session  # noqa: E402

from tenderhunt.db import get_engine, init_db  # noqa: E402
from tenderhunt.telegram import handle_update, telegram_bot  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request log would show the token in URLs
    bot = telegram_bot()
    if bot is None:
        sys.exit("TELEGRAM_BOT_TOKEN is not set in backend/.env")
    engine = get_engine()
    init_db(engine)
    me = bot.call("getMe")
    bot.call("deleteWebhook")  # polling and a webhook cannot both be active
    logging.info("Polling as @%s. Stop with Ctrl+C.", me["username"])
    offset = 0
    while True:
        updates = bot.call("getUpdates", offset=offset, timeout=50, allowed_updates=["message"])
        for update in updates:
            offset = update["update_id"] + 1
            text = (update.get("message") or {}).get("text", "")
            logging.info("Update: %s", text.split(" ")[0][:20])  # the command only, never the link code
            with Session(engine) as session:
                try:
                    handle_update(session, bot, update)
                except Exception:  # noqa: BLE001
                    logging.exception("Update failed")


if __name__ == "__main__":
    main()
