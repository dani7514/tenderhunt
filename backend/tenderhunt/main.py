import hashlib
import logging
import threading
import hmac
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import BackgroundTasks, Body, Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from tenderhunt.config import get_settings
from tenderhunt.db import get_session, init_db
from tenderhunt.config import get_settings as settings_now
from tenderhunt.matching import Judge, gemini_judge, match_company
from tenderhunt.models import Company, Match, TelegramLink, Tender
from tenderhunt.telegram import Bot, handle_update, new_link_code, telegram_bot
from tenderhunt.profiles import CATEGORIES, REGIONS, screen
from tenderhunt.schemas import (
    CandidateOut, CompanyCreated, CompanyIn, CompanyOut, MatchOut, MatchRun, ProfileOptions, TelegramLinkOut,
    TelegramStatus, TenderDetail, TenderPage, TenderOut,
)

SessionDep = Annotated[Session, Depends(get_session)]


def get_judge() -> Judge | None:
    return gemini_judge()


JudgeDep = Annotated[Judge | None, Depends(get_judge)]


def get_bot() -> Bot | None:
    return telegram_bot()


BotDep = Annotated[Bot | None, Depends(get_bot)]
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


log = logging.getLogger(__name__)
_round_lock = threading.Lock()


def register_webhook() -> None:
    """Once deployed, point Telegram at this API (best effort: the API runs without it)."""
    settings = settings_now()
    bot = telegram_bot()
    if bot is None or not settings.public_url or settings.telegram_webhook_secret is None:
        return
    try:
        bot.call("setWebhook", url=f"{settings.public_url.rstrip('/')}/telegram/webhook",
                 secret_token=settings.telegram_webhook_secret.get_secret_value(), allowed_updates=["message"])
        log.info("Telegram webhook registered")
    except Exception as error:  # noqa: BLE001
        log.warning("Could not register the Telegram webhook: %s", error)


def run_round_in_background() -> None:
    from tenderhunt.db import get_engine
    from tenderhunt.hunt import run_round

    if not _round_lock.acquire(blocking=False):
        log.info("A round is already running")
        return
    try:
        with Session(get_engine()) as session:
            run_round(session)
    except Exception:  # noqa: BLE001
        log.exception("Round failed")
    finally:
        _round_lock.release()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.getLogger("httpx").setLevel(logging.WARNING)  # its request log would show the bot token in URLs
    init_db()
    register_webhook()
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

    @app.post("/companies/{company_id}/match", response_model=MatchRun)
    def run_matching(company_id: str, session: SessionDep, judge: JudgeDep, x_edit_token: EditToken = None):
        """Let the AI judge this profile's candidates not judged yet. Uses free-tier quota, so it needs the edit key."""
        company = _editable(session, company_id, x_edit_token)
        if judge is None:
            raise HTTPException(503, "AI matching is not set up (no GEMINI_API_KEY)")
        return match_company(session, company, judge, limit=settings_now().judge_limit)

    @app.get("/companies/{company_id}/matches", response_model=list[MatchOut])
    def company_matches(
        company_id: str,
        session: SessionDep,
        include_rejected: bool = False,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ):
        """Open tenders the AI judged for the current profile: fits first, then maybes, best keyword score first."""
        company = _company(session, company_id)
        now = datetime.now(timezone.utc)
        stmt = (
            select(Match).join(Tender, Tender.id == Match.tender_id)
            .where(Match.company_id == company.id, Match.profile_version >= company.updated_at)
            .where(or_(Tender.deadline.is_(None), Tender.deadline >= now))
        )
        if not include_rejected:
            stmt = stmt.where(Match.verdict != "no")
        order = {"fit": 0, "maybe": 1, "no": 2}
        rows = sorted(session.scalars(stmt), key=lambda m: (order[m.verdict], -m.score))[:limit]
        return [
            MatchOut(tender=TenderOut.model_validate(session.get(Tender, m.tender_id)), verdict=m.verdict,
                     reason=m.reason, score=m.score, matched=m.matched, model=m.model, judged_at=m.judged_at)
            for m in rows
        ]

    @app.post("/companies/{company_id}/telegram-link", response_model=TelegramLinkOut)
    def telegram_link(company_id: str, session: SessionDep, x_edit_token: EditToken = None):
        """A one-time t.me link that connects a Telegram chat to this profile."""
        company = _editable(session, company_id, x_edit_token)
        code, expires = new_link_code(session, company)
        return TelegramLinkOut(url=f"https://t.me/{settings_now().telegram_bot_username}?start={code}", expires_at=expires)

    @app.get("/companies/{company_id}/telegram", response_model=TelegramStatus)
    def telegram_status(company_id: str, session: SessionDep):
        link = session.get(TelegramLink, _company(session, company_id).id)
        return TelegramStatus(connected=link is not None, linked_at=link.linked_at if link else None)

    @app.post("/telegram/webhook", include_in_schema=False)
    def telegram_webhook(
        session: SessionDep,
        bot: BotDep,
        update: Annotated[dict, Body()],
        secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
    ):
        expected = settings_now().telegram_webhook_secret
        if bot is None or expected is None:
            raise HTTPException(404)
        if not secret or not hmac.compare_digest(secret, expected.get_secret_value()):
            raise HTTPException(403)
        handle_update(session, bot, update)
        return {"ok": True}

    @app.post("/tasks/hunt", status_code=202, include_in_schema=False)
    def hunt(background: BackgroundTasks, secret: Annotated[str | None, Header(alias="X-Task-Secret")] = None):
        """Run a round (fetch, match, alert) after answering. Called by the scheduler."""
        expected = settings_now().task_secret
        if expected is None:
            raise HTTPException(404)
        if not secret or not hmac.compare_digest(secret, expected.get_secret_value()):
            raise HTTPException(403)
        background.add_task(run_round_in_background)
        return {"started": True}

    return app


app = create_app()
