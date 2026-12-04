"""Let the AI judge new candidate tenders for every company profile. Run after fetch_tenders.py.

Usage (from the backend/ folder):
    python scripts/run_matching.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from tenderhunt.config import get_settings  # noqa: E402
from tenderhunt.db import get_engine, init_db  # noqa: E402
from tenderhunt.matching import gemini_judge, match_company  # noqa: E402
from tenderhunt.models import Company  # noqa: E402


def main() -> None:
    judge = gemini_judge()
    if judge is None:
        sys.exit("GEMINI_API_KEY is not set: nothing to do.")
    engine = get_engine()
    init_db(engine)
    with Session(engine) as session:
        for company in session.scalars(select(Company).order_by(Company.created_at)):
            counts = match_company(session, company, judge, limit=get_settings().judge_limit)
            print(f"{company.name}: {counts}")


if __name__ == "__main__":
    main()
