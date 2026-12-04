"""The Telegram bot: linking a chat to a profile, commands, and sending alerts.

Updates arrive either by long polling (scripts/run_bot.py, for local use) or by webhook (POST /telegram/webhook,
once deployed); both go through `handle_update`.
"""

from __future__ import annotations

import hashlib
import html
import logging
import secrets
from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Protocol

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from tenderhunt.models import Company, LinkCode, Match, TelegramLink, Tender

log = logging.getLogger(__name__)

LINK_VALID_FOR = timedelta(hours=1)
VERDICT_LABEL = {"fit": "✅ Good fit", "maybe": "🤔 Possible fit"}


class Bot(Protocol):
    def send(self, chat_id: int, text: str, buttons: Sequence[tuple[str, str]] = ()) -> None:
        """Send an HTML message, with optional link buttons (label, url)."""
        ...


class TelegramBot:
    """Thin client for the Bot API. The token is never logged."""

    def __init__(self, token: str, client: httpx.Client | None = None):
        self._base = f"https://api.telegram.org/bot{token}"
        self.client = client or httpx.Client(timeout=70)

    def call(self, method: str, **params) -> dict | list | bool:
        response = self.client.post(f"{self._base}/{method}", json=params)
        body = response.json()
        if not body.get("ok"):
            raise RuntimeError(f"Telegram {method} failed: {body.get('description')}")
        return body["result"]

    def send(self, chat_id: int, text: str, buttons: Sequence[tuple[str, str]] = ()) -> None:
        params: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML", "link_preview_options": {"is_disabled": True}}
        if buttons:
            params["reply_markup"] = {"inline_keyboard": [[{"text": label, "url": url}] for label, url in buttons]}
        self.call("sendMessage", **params)


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def new_link_code(session: Session, company: Company, now: datetime | None = None) -> tuple[str, datetime]:
    """A fresh one-time code for this company (older unused codes for it stop working)."""
    now = now or datetime.now(timezone.utc)
    for old in session.scalars(select(LinkCode).where(LinkCode.company_id == company.id)):
        session.delete(old)
    code = secrets.token_urlsafe(18)  # Telegram allows [A-Za-z0-9_-], up to 64 characters, in /start
    expires = now + LINK_VALID_FOR
    session.add(LinkCode(code_hash=_hash(code), company_id=company.id, expires_at=expires))
    session.commit()
    return code, expires


# --- messages ---------------------------------------------------------------

def _e(text: str | None) -> str:
    return html.escape(text or "")


def deadline_text(tender: Tender) -> str:
    if tender.deadline is None:
        return "not given"
    text = _utc(tender.deadline).strftime("%d %b %Y")
    return f"{text}, {tender.deadline_note}" if tender.deadline_note else text


def alert_text(company: Company, tender: Tender, match: Match) -> str:
    lines = [
        f"<b>{VERDICT_LABEL.get(match.verdict, match.verdict)}</b> for {_e(company.name)}",
        "",
        f"<b>{_e(tender.title)}</b>",
    ]
    if tender.buyer:
        lines.append(f"🏢 {_e(tender.buyer)}")
    lines.append(f"📅 Deadline: {_e(deadline_text(tender))}")
    lines.append(f"📄 {_e(tender.notice_type)}" + (f" · {_e(tender.category)}" if tender.category else ""))
    lines.extend(["", f"<i>{_e(match.reason)}</i>"])
    return "\n".join(lines)


HELP = (
    "I send you public tenders in Ethiopia that fit your business.\n\n"
    "1. Set up your company profile on the TenderHunt page.\n"
    "2. Use its <b>Connect Telegram</b> link to connect this chat.\n\n"
    "Commands:\n/matches — open tenders that fit\n/stop — stop alerts in this chat\n/help — this message"
)


# --- updates ----------------------------------------------------------------

def _open_matches(session: Session, company: Company, now: datetime) -> list[tuple[Match, Tender]]:
    rows = []
    for match in session.scalars(select(Match).where(Match.company_id == company.id, Match.verdict != "no")):
        tender = session.get(Tender, match.tender_id)
        current = _utc(match.profile_version) >= _utc(company.updated_at)
        if tender and current and (tender.deadline is None or _utc(tender.deadline) >= now):
            rows.append((match, tender))
    order = {"fit": 0, "maybe": 1}
    rows.sort(key=lambda row: (order.get(row[0].verdict, 2), -row[0].score))
    return rows


def _companies_for_chat(session: Session, chat_id: int) -> list[Company]:
    links = session.scalars(select(TelegramLink).where(TelegramLink.chat_id == chat_id))
    return [company for link in links if (company := session.get(Company, link.company_id))]


def handle_update(session: Session, bot: Bot, update: dict, now: datetime | None = None) -> None:
    """React to one update from Telegram. Only private text messages are handled."""
    now = now or datetime.now(timezone.utc)
    message = update.get("message") or {}
    chat = message.get("chat") or {}
    text = (message.get("text") or "").strip()
    if chat.get("type") != "private" or not text.startswith("/"):
        return
    chat_id = chat["id"]
    command, _, argument = text.partition(" ")
    command = command.split("@")[0].lower()

    if command == "/start" and argument.strip():
        link_code = session.get(LinkCode, _hash(argument.strip()))
        if link_code is None or _utc(link_code.expires_at) < now:
            bot.send(chat_id, "This link is not valid any more. Get a new <b>Connect Telegram</b> link from your profile page.")
            return
        company = session.get(Company, link_code.company_id)
        session.delete(link_code)
        link = session.get(TelegramLink, link_code.company_id)
        if link is None:
            session.add(TelegramLink(company_id=link_code.company_id, chat_id=chat_id, linked_at=now))
        else:
            link.chat_id, link.linked_at = chat_id, now
        session.commit()
        count = len(_open_matches(session, company, now)) if company else 0
        bot.send(chat_id, f"Connected: you will get tenders for <b>{_e(company.name if company else '')}</b> here."
                 + (f"\n\n{count} open tender{'s' if count != 1 else ''} already fit{'s' if count == 1 else ''}: send /matches." if count else
                    "\n\nI'll message you when a new tender fits."))
    elif command in ("/start", "/help"):
        bot.send(chat_id, HELP)
    elif command == "/matches":
        companies = _companies_for_chat(session, chat_id)
        if not companies:
            bot.send(chat_id, "This chat is not connected to a company profile yet.\n\n" + HELP)
            return
        for company in companies:
            rows = _open_matches(session, company, now)
            if not rows:
                bot.send(chat_id, f"No open tenders fit <b>{_e(company.name)}</b> right now. I'll message you when one does.")
                continue
            for match, tender in rows[:5]:
                bot.send(chat_id, alert_text(company, tender, match), [("Open the notice", tender.url)])
                match.notified_at = match.notified_at or now  # shown: no separate alert later
            session.commit()
            if len(rows) > 5:
                bot.send(chat_id, f"…and {len(rows) - 5} more for {_e(company.name)} on your profile page.")
    elif command == "/stop":
        links = list(session.scalars(select(TelegramLink).where(TelegramLink.chat_id == chat_id)))
        for link in links:
            session.delete(link)
        session.commit()
        bot.send(chat_id, "Alerts stopped for this chat." if links else "This chat was not getting alerts.")
    else:
        bot.send(chat_id, "I don't know that command.\n\n" + HELP)


# --- alerts -----------------------------------------------------------------

def send_alerts(session: Session, bot: Bot, *, per_company: int, now: datetime | None = None) -> dict[str, int]:
    """Send each linked company its fits and maybes not sent before. A failed send is retried next run."""
    now = now or datetime.now(timezone.utc)
    counts = {"sent": 0, "failed": 0, "waiting": 0}
    for link in session.scalars(select(TelegramLink)).all():
        company = session.get(Company, link.company_id)
        if company is None:
            continue
        new = [(m, t) for m, t in _open_matches(session, company, now) if m.notified_at is None]
        for match, tender in new[:per_company]:
            try:
                bot.send(link.chat_id, alert_text(company, tender, match), [("Open the notice", tender.url)])
            except Exception as error:  # noqa: BLE001  (network or Telegram refusal: retry next run)
                log.warning("Alert to %s failed: %s", company.id, error)
                counts["failed"] += 1
                continue
            match.notified_at = now
            counts["sent"] += 1
            session.commit()
        if len(new) > per_company:
            counts["waiting"] += len(new) - per_company
            bot.send(link.chat_id, f"{len(new) - per_company} more new tenders fit {_e(company.name)}: send /matches.")
    return counts


def telegram_bot() -> TelegramBot | None:
    from tenderhunt.config import get_settings

    token = get_settings().telegram_bot_token
    return TelegramBot(token.get_secret_value()) if token else None
