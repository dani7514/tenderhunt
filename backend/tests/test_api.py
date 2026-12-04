import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tenderhunt.ingest import store
from tenderhunt.sources import worldbank

PAGE = json.loads((Path(__file__).parent / "fixtures" / "worldbank_page.json").read_text(encoding="utf-8"))


def load(session_factory, past_deadline_for: str | None = None):
    notices = [worldbank.parse_notice(item) for item in PAGE["procnotices"]]
    for notice in notices:
        notice.deadline = datetime.now(timezone.utc) + timedelta(days=10)
        if notice.source_id == past_deadline_for:
            notice.deadline = datetime.now(timezone.utc) - timedelta(days=1)
    with session_factory() as session:
        store(session, notices)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_list_open_tenders_newest_first(client, session_factory):
    load(session_factory, past_deadline_for="OP90000002")
    page = client.get("/tenders").json()
    assert page["total"] == 2
    assert [t["title"][:20] for t in page["items"]] == ["Supply of water mete", "An old notice, publi"]
    assert client.get("/tenders", params={"status": "all"}).json()["total"] == 3


def test_search_and_filters(client, session_factory):
    load(session_factory)
    assert client.get("/tenders", params={"q": "water meters"}).json()["total"] == 1
    assert client.get("/tenders", params={"q": "lot 2"}).json()["total"] == 1  # matches the notice text
    assert client.get("/tenders", params={"category": "works"}).json()["total"] == 1
    assert client.get("/tenders", params={"source": "other"}).json()["total"] == 0


def test_tender_detail(client, session_factory):
    load(session_factory)
    first = client.get("/tenders").json()["items"][0]
    detail = client.get(f"/tenders/{first['id']}").json()
    assert "Lot 1: meters" in detail["text"] and detail["contact"]["name"] == "Procurement Officer"
    assert client.get("/tenders/nope").status_code == 404
