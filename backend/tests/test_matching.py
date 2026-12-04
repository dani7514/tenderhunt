import json
from datetime import datetime, timedelta, timezone

import pytest

from tenderhunt.main import get_judge
from tenderhunt.matching import BATCH_SIZE, JudgeError, Verdict, build_prompt, match_company, parse_response
from tenderhunt.models import Company, Match, Tender

SOON = datetime.now(timezone.utc) + timedelta(days=10)


class FakeJudge:
    model = "fake-model"

    def __init__(self, fail_after: int | None = None):
        self.batches: list[list[str]] = []
        self.fail_after = fail_after

    def judge(self, company, tenders):
        if self.fail_after is not None and len(self.batches) >= self.fail_after:
            raise JudgeError("busy")
        self.batches.append([t.title for t in tenders])
        return [Verdict("no" if "repair" in t.title else "fit", f"Reason for {t.title}") for t in tenders]


def add_tenders(session, titles, deadline=SOON):
    tenders = [Tender(source="t", source_id=title, url="u", title=title, notice_type="Invitation for Bids",
                      category="goods", deadline=deadline) for title in titles]
    session.add_all(tenders)
    session.commit()
    return tenders


def make_company(session, **overrides):
    values = dict(name="Acme", description="We supply laptops and desktops.", keywords=["laptop"],
                  edit_token_hash="x", updated_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
    values.update(overrides)
    company = Company(**values)
    session.add(company)
    session.commit()
    return company


def test_prompt_holds_the_profile_and_numbered_tenders():
    company = Company(name="Acme", description="We supply laptops.", keywords=["laptop"], regions=["Amhara"])
    tenders = [Tender(title="Laptops", notice_type="IFB", category="goods", text="x" * 2000),
               Tender(title="Desks", notice_type="IFB", category=None, text="")]
    prompt = build_prompt(company, tenders)
    assert "What it does: We supply laptops." in prompt and "Works in: Amhara" in prompt
    assert "[1] Laptops" in prompt and "[2] Desks" in prompt and "(no text)" in prompt
    assert "x" * 1500 + " ..." in prompt and "x" * 1501 not in prompt


def test_parse_response_in_order_and_complete():
    raw = json.dumps({"results": [{"tender": 2, "verdict": "No", "reason": "Wrong goods."},
                                  {"tender": 1, "verdict": "fit", "reason": "Exactly your goods."}]})
    assert parse_response(raw, 2) == [Verdict("fit", "Exactly your goods."), Verdict("no", "Wrong goods.")]
    with pytest.raises(JudgeError):
        parse_response(json.dumps({"results": [{"tender": 1, "verdict": "fit", "reason": "ok"}]}), 2)
    with pytest.raises(JudgeError):
        parse_response("not json", 1)


def test_judges_in_batches_and_only_once_per_profile_version(session_factory):
    with session_factory() as session:
        add_tenders(session, [f"Laptops lot {i}" for i in range(BATCH_SIZE + 2)] + ["Laptop repair"])
        company = make_company(session)
        judge = FakeJudge()
        counts = match_company(session, company, judge, limit=50)
        assert counts == {"judged": BATCH_SIZE + 3, "fit": BATCH_SIZE + 2, "maybe": 0, "no": 1, "left": 0}
        assert [len(b) for b in judge.batches] == [BATCH_SIZE, 3]
        assert match_company(session, company, judge, limit=50)["judged"] == 0  # nothing new

        company.updated_at = datetime(2026, 12, 5, tzinfo=timezone.utc)  # profile edited: judge again
        session.commit()
        assert match_company(session, company, judge, limit=50)["judged"] == BATCH_SIZE + 3
        assert session.query(Match).count() == BATCH_SIZE + 3


def test_skips_closed_tenders_respects_the_limit_and_stops_when_busy(session_factory):
    with session_factory() as session:
        add_tenders(session, ["Laptops closed"], deadline=datetime.now(timezone.utc) - timedelta(days=1))
        add_tenders(session, [f"Laptops {i}" for i in range(BATCH_SIZE * 2)])
        company = make_company(session)
        assert match_company(session, company, FakeJudge(), limit=3)["judged"] == 3
        counts = match_company(session, company, FakeJudge(fail_after=1), limit=50)
        assert counts["judged"] == BATCH_SIZE and counts["left"] == BATCH_SIZE * 2 - 3 - BATCH_SIZE
        assert "Laptops closed" not in {m.tender_id for m in session.query(Match)}


PROFILE = {"name": "Acme PLC", "description": "We supply laptops and desktops.", "keywords": ["laptop"]}


def test_match_endpoints(client, session_factory):
    with session_factory() as session:
        add_tenders(session, ["Supply of laptops", "Laptop repair services", "Office chairs"])
    client.app.dependency_overrides[get_judge] = lambda: FakeJudge()
    made = client.post("/companies", json=PROFILE).json()
    url = f"/companies/{made['id']}"

    assert client.post(f"{url}/match").status_code == 403  # judging spends quota: needs the edit key
    run = client.post(f"{url}/match", headers={"X-Edit-Token": made["edit_token"]}).json()
    assert run == {"judged": 2, "fit": 1, "maybe": 0, "no": 1, "left": 0}

    matches = client.get(f"{url}/matches").json()
    assert [(m["tender"]["title"], m["verdict"]) for m in matches] == [("Supply of laptops", "fit")]
    assert matches[0]["reason"] == "Reason for Supply of laptops"
    assert len(client.get(f"{url}/matches", params={"include_rejected": True}).json()) == 2

    # After an edit, old verdicts no longer show until the profile is judged again.
    client.put(url, json={**PROFILE, "description": "We supply and repair laptops."},
               headers={"X-Edit-Token": made["edit_token"]})
    assert client.get(f"{url}/matches").json() == []


def test_match_without_ai_key(client):
    client.app.dependency_overrides[get_judge] = lambda: None
    made = client.post("/companies", json=PROFILE).json()
    response = client.post(f"/companies/{made['id']}/match", headers={"X-Edit-Token": made["edit_token"]})
    assert response.status_code == 503
