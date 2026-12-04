import hashlib
import hmac
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from tenderhunt.config import get_settings
from tenderhunt.db import get_session, init_db
from tenderhunt.models import Company, Tender
from tenderhunt.profiles import CATEGORIES, REGIONS, screen
from tenderhunt.schemas import (
    CandidateOut, CompanyCreated, CompanyIn, CompanyOut, ProfileOptions, TenderDetail, TenderPage, TenderOut,
)

SessionDep = Annotated[Session, Depends(get_session)]
EditToken = Annotated[str | None, Header(alias="X-Edit-Token", description="The profile's secret edit key")]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _company(session: Session, company_id: str) -> Company:
    company = session.get(Company, company_id)
    if company is None:
        raise HTTPException(404, "Company profile not found")
    return company


def _editable(session: Session, company_id: str, token: str | None) -> Company:
    company = _company(session, company_id)
    if not token or not hmac.compare_digest(_hash(token), company.edit_token_hash):
        raise HTTPException(403, "Wrong or missing edit key (X-Edit-Token)")
    return company


def _open_tenders(session: Session) -> list[Tender]:
    now = datetime.now(timezone.utc)
    return list(session.scalars(select(Tender).where(or_(Tender.deadline.is_(None), Tender.deadline >= now))))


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

    @app.get("/profile-options", response_model=ProfileOptions)
    def profile_options():
        return ProfileOptions(categories=list(CATEGORIES), regions=list(REGIONS))

    @app.post("/companies", response_model=CompanyCreated, status_code=201)
    def create_company(body: CompanyIn, session: SessionDep):
        token = secrets.token_urlsafe(24)
        company = Company(**body.model_dump(), edit_token_hash=_hash(token))
        session.add(company)
        session.commit()
        return CompanyCreated(**CompanyOut.model_validate(company).model_dump(), edit_token=token)

    @app.get("/companies/{company_id}", response_model=CompanyOut)
    def get_company(company_id: str, session: SessionDep):
        return _company(session, company_id)

    @app.put("/companies/{company_id}", response_model=CompanyOut)
    def update_company(company_id: str, body: CompanyIn, session: SessionDep, x_edit_token: EditToken = None):
        company = _editable(session, company_id, x_edit_token)
        for key, value in body.model_dump().items():
            setattr(company, key, value)
        company.updated_at = datetime.now(timezone.utc)
        session.commit()
        return company

    @app.delete("/companies/{company_id}", status_code=204)
    def delete_company(company_id: str, session: SessionDep, x_edit_token: EditToken = None):
        session.delete(_editable(session, company_id, x_edit_token))
        session.commit()
        return Response(status_code=204)

    @app.get("/companies/{company_id}/candidates", response_model=list[CandidateOut])
    def company_candidates(company_id: str, session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20):
        """Open tenders that the profile's keywords, categories and regions pick out, best first."""
        company = _company(session, company_id)
        return [
            CandidateOut(tender=TenderOut.model_validate(c.tender), score=c.score, matched=c.matched)
            for c in screen(company, _open_tenders(session))[:limit]
        ]

    return app


app = create_app()
