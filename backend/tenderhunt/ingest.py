"""Store notices from the sources: new ones are added, known ones updated (sources correct notices)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import asdict
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from tenderhunt.models import Tender
from tenderhunt.sources.base import Notice


def store(session: Session, notices: Iterable[Notice]) -> dict[str, int]:
    counts = {"new": 0, "updated": 0, "unchanged": 0}
    for notice in notices:
        values = asdict(notice)
        tender = session.scalars(
            select(Tender).where(Tender.source == notice.source, Tender.source_id == notice.source_id)
        ).first()
        if tender is None:
            session.add(Tender(**values))
            counts["new"] += 1
            continue
        changed = {key: value for key, value in values.items() if getattr(tender, key) != value}
        # Dates from the database come back without time zone on some engines: compare as UTC.
        if "deadline" in changed and tender.deadline and notice.deadline:
            stored = tender.deadline if tender.deadline.tzinfo else tender.deadline.replace(tzinfo=timezone.utc)
            if stored == notice.deadline:
                changed.pop("deadline")
        if changed:
            for key, value in changed.items():
                setattr(tender, key, value)
            tender.updated_at = datetime.now(timezone.utc)
            counts["updated"] += 1
        else:
            counts["unchanged"] += 1
    session.commit()
    return counts
