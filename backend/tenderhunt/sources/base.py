"""What every tender source produces, and small helpers they share."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime

USER_AGENT = "TenderHunt/0.1 (tender alerts for businesses; https://github.com/dani7514/tenderhunt)"


@dataclass
class Notice:
    """One tender as read from a source, before it is stored."""

    source: str
    source_id: str
    url: str
    title: str
    notice_type: str
    category: str | None = None
    method: str | None = None
    buyer: str | None = None
    country: str | None = None
    location: str | None = None
    reference: str | None = None
    project: str | None = None
    text: str = ""
    published_on: date | None = None
    deadline: datetime | None = None
    deadline_note: str | None = None
    contact: dict = field(default_factory=dict)


def html_to_text(markup: str | None) -> str:
    """Plain text from a notice's HTML: paragraphs and list items on their own lines."""
    if not markup:
        return ""
    text = re.sub(r"(?i)<\s*(br|/p|/div|/li|/tr|/h[1-6])\s*/?>", "\n", markup)
    text = re.sub(r"(?i)<\s*li[^>]*>", "- ", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text).replace("\xa0", " ")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
