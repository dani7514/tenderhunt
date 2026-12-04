from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from tenderhunt.config import get_settings
from tenderhunt.db import get_session, init_db
from tenderhunt.models import Tender
from tenderhunt.schemas import TenderDetail, TenderPage

SessionDep = Annotated[Session, Depends(get_session)]


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app(*, run_startup: bool = True) -> FastAPI:
    app = FastAPI(title="TenderHunt API", version="0.1.0", lifespan=lifespan if run_startup else None)
    settings = get_settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=settings.cors_origin_regex,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/tenders", response_model=TenderPage)
    def list_tenders(
        session: SessionDep,
        q: Annotated[str | None, Query(max_length=200, description="Words in the title, buyer or notice")] = None,
        status: Literal["open", "all"] = "open",
        source: str | None = None,
        category: str | None = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 20,
        offset: Annotated[int, Query(ge=0)] = 0,
    ):
        """Tenders, newest first. 'open' keeps those whose deadline has not passed (or is not known)."""
        stmt = select(Tender)
        if status == "open":
            stmt = stmt.where(or_(Tender.deadline.is_(None), Tender.deadline >= datetime.now(timezone.utc)))
        if source:
            stmt = stmt.where(Tender.source == source)
        if category:
            stmt = stmt.where(Tender.category == category)
        for word in (q or "").lower().split():
            pattern = f"%{word}%"
            stmt = stmt.where(or_(
                func.lower(Tender.title).like(pattern), func.lower(Tender.buyer).like(pattern),
                func.lower(Tender.text).like(pattern),
            ))
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = session.scalars(
            stmt.order_by(Tender.published_on.desc().nulls_last(), Tender.first_seen.desc()).limit(limit).offset(offset)
        ).all()
        return TenderPage(total=total or 0, items=rows)

    @app.get("/tenders/{tender_id}", response_model=TenderDetail)
    def get_tender(tender_id: str, session: SessionDep):
        tender = session.get(Tender, tender_id)
        if tender is None:
            raise HTTPException(404, "Tender not found")
        return tender

    return app


app = create_app()
