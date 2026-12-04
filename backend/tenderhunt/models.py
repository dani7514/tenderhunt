import uuid
from datetime import date, datetime, timezone

from sqlalchemy import JSON, BigInteger, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from tenderhunt.db import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Tender(Base):
    """One procurement notice from one source (a tender, bid invitation or request for expressions of interest)."""

    __tablename__ = "tenders"
    __table_args__ = (UniqueConstraint("source", "source_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    source: Mapped[str] = mapped_column(String(30), index=True)  # e.g. "worldbank"
    source_id: Mapped[str] = mapped_column(String(100))  # the notice's id at the source
    url: Mapped[str] = mapped_column(String(500))

    title: Mapped[str] = mapped_column(Text)
    notice_type: Mapped[str] = mapped_column(String(80))  # e.g. "Invitation for Bids"
    category: Mapped[str | None] = mapped_column(String(40))  # goods, works, consulting, non-consulting services
    method: Mapped[str | None] = mapped_column(String(100))  # procurement method, e.g. "Request for Bids"
    buyer: Mapped[str | None] = mapped_column(Text)  # procuring organisation
    country: Mapped[str | None] = mapped_column(String(100), index=True)
    location: Mapped[str | None] = mapped_column(Text)
    reference: Mapped[str | None] = mapped_column(String(200))  # bid reference number
    project: Mapped[str | None] = mapped_column(Text)  # funding project, if any
    text: Mapped[str] = mapped_column(Text, default="")  # full notice as plain text

    published_on: Mapped[date | None] = mapped_column(Date, index=True)
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    deadline_note: Mapped[str | None] = mapped_column(String(100))  # e.g. local time as given by the source

    contact: Mapped[dict] = mapped_column(JSON, default=dict)  # name, email, phone, address as published
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Company(Base):
    """A business looking for tenders: what it does and what it wants to hear about."""

    __tablename__ = "companies"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)  # what the company sells or does, in its own words
    keywords: Mapped[list] = mapped_column(JSON, default=list)  # words or phrases a fitting tender would use
    exclude: Mapped[list] = mapped_column(JSON, default=list)  # words that rule a tender out
    categories: Mapped[list] = mapped_column(JSON, default=list)  # empty: any category
    regions: Mapped[list] = mapped_column(JSON, default=list)  # empty: anywhere in the country
    edit_token_hash: Mapped[str] = mapped_column(String(64))  # SHA-256 of the secret edit key
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class Match(Base):
    """The AI's verdict on one tender for one company profile (as the profile was when judged)."""

    __tablename__ = "matches"

    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    tender_id: Mapped[str] = mapped_column(String(36), ForeignKey("tenders.id", ondelete="CASCADE"), primary_key=True)
    verdict: Mapped[str] = mapped_column(String(10))  # "fit", "maybe" or "no"
    reason: Mapped[str] = mapped_column(Text)  # one or two sentences for the company
    score: Mapped[int] = mapped_column(default=0)  # keyword score from the screen
    matched: Mapped[list] = mapped_column(JSON, default=list)  # keywords found
    model: Mapped[str] = mapped_column(String(60))
    profile_version: Mapped[datetime] = mapped_column(DateTime(timezone=True))  # company.updated_at when judged
    judged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # sent on Telegram (phase 4)


class TelegramLink(Base):
    """The Telegram chat that receives a company's alerts."""

    __tablename__ = "telegram_links"

    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, index=True)
    linked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class LinkCode(Base):
    """A one-time code, inside a t.me link, that connects a Telegram chat to a company profile."""

    __tablename__ = "link_codes"

    code_hash: Mapped[str] = mapped_column(String(64), primary_key=True)  # SHA-256 of the code
    company_id: Mapped[str] = mapped_column(String(36), ForeignKey("companies.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
