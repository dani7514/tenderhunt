"""World Bank procurement notices for projects in one country.

Official public API (no key): https://search.worldbank.org/api/v2/procnotices
Only notices a business can still respond to are kept: invitations for bids and requests for expressions of
interest. Contract awards and general procurement notices are skipped.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from datetime import date, datetime, timedelta, timezone

import httpx

from tenderhunt.sources.base import USER_AGENT, Notice, html_to_text

API_URL = "https://search.worldbank.org/api/v2/procnotices"
NOTICE_URL = "https://projects.worldbank.org/en/projects-operations/procurement-detail/{id}"
NOTICE_TYPES = ("Invitation for Bids", "Request for Expression of Interest")
PAGE_SIZE = 50
CATEGORIES = {"GO": "goods", "CW": "works", "CS": "consulting services", "NC": "non-consulting services"}


def parse_notice(item: dict) -> Notice:
    deadline = None
    if raw := item.get("submission_deadline_date"):
        deadline = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    published = None
    if raw := item.get("noticedate"):
        published = datetime.strptime(raw, "%d-%b-%Y").date()
    description = " ".join((item.get("bid_description") or "").split())
    contact = {
        key: item[field]
        for key, field in (("organization", "contact_organization"), ("name", "contact_name"),
                           ("email", "contact_email"), ("phone", "contact_phone_no"), ("address", "contact_address"))
        if item.get(field)
    }
    time_of_day = item.get("submission_deadline_time")
    return Notice(
        source="worldbank",
        source_id=item["id"],
        url=NOTICE_URL.format(id=item["id"]),
        title=description or item.get("project_name") or item["id"],
        notice_type=item.get("notice_type") or "Notice",
        category=CATEGORIES.get(item.get("procurement_group") or ""),
        method=item.get("procurement_method_name"),
        buyer=item.get("contact_organization"),
        country=item.get("project_ctry_name"),
        location=item.get("contact_address"),
        reference=item.get("bid_reference_no"),
        project=item.get("project_name"),
        text=html_to_text(item.get("notice_text")),
        published_on=published,
        deadline=deadline,
        deadline_note=f"{time_of_day} local time" if time_of_day else None,
        contact=contact,
    )


def fetch(
    country: str,
    *,
    since: date,
    client: httpx.Client | None = None,
    pause: float = 1.0,
    max_pages: int = 20,
    sleep: Callable[[float], None] = time.sleep,
) -> Iterator[Notice]:
    """Notices of the kept types published on or after `since`, newest first."""
    own_client = client is None
    client = client or httpx.Client(timeout=60, headers={"User-Agent": USER_AGENT})
    try:
        for notice_type in NOTICE_TYPES:
            for page in range(max_pages):
                if page:
                    sleep(pause)  # be gentle with a free public API
                response = client.get(API_URL, params={
                    "format": "json", "project_ctry_name": country, "notice_type_exact": notice_type,
                    "rows": PAGE_SIZE, "os": page * PAGE_SIZE,
                })
                response.raise_for_status()
                items = response.json().get("procnotices") or []
                older = False
                for item in items:
                    notice = parse_notice(item)
                    if notice.published_on and notice.published_on < since:
                        older = True  # newest first: the rest of this type is older still
                        break
                    yield notice
                if older or len(items) < PAGE_SIZE:
                    break
            sleep(pause)
    finally:
        if own_client:
            client.close()


def default_since(days: int) -> date:
    return datetime.now(timezone.utc).date() - timedelta(days=days)
