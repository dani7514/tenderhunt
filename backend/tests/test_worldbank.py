import json
from datetime import date, datetime, timezone
from pathlib import Path

import httpx

from tenderhunt.ingest import store
from tenderhunt.models import Tender
from tenderhunt.sources import worldbank

PAGE = json.loads((Path(__file__).parent / "fixtures" / "worldbank_page.json").read_text(encoding="utf-8"))


def test_parse_notice():
    notice = worldbank.parse_notice(PAGE["procnotices"][0])
    assert notice.source == "worldbank" and notice.source_id == "OP90000001"
    assert notice.url.endswith("/procurement-detail/OP90000001")
    assert notice.title == "Supply of water meters and fittings for ten towns"
    assert (notice.category, notice.method, notice.buyer) == ("goods", "Request for Bids", "Example Water Utility")
    assert notice.published_on == date(2026, 12, 3)
    assert notice.deadline == datetime(2027, 1, 11, tzinfo=timezone.utc)
    assert notice.deadline_note == "05:00 local time"
    assert "water meters and fittings" in notice.text and "- Lot 1: meters" in notice.text
    assert "<" not in notice.text and "&nbsp;" not in notice.text
    assert notice.contact["email"] == "procurement@example.org"
    assert worldbank.parse_notice(PAGE["procnotices"][1]).category == "works"


def fake_api(calls):
    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(request.url.params))
        if request.url.params["notice_type_exact"] == "Invitation for Bids":
            return httpx.Response(200, json=PAGE)
        return httpx.Response(200, json={"procnotices": []})
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_fetch_stops_at_notices_older_than_the_window():
    calls = []
    notices = list(worldbank.fetch("Ethiopia", since=date(2026, 11, 1), client=fake_api(calls), sleep=lambda _: None))
    assert [n.source_id for n in notices] == ["OP90000001", "OP90000002"]
    assert {c["notice_type_exact"] for c in calls} == set(worldbank.NOTICE_TYPES)
    assert all(c["project_ctry_name"] == "Ethiopia" for c in calls)


def test_fetch_pages_until_a_short_page():
    full = {"procnotices": [dict(PAGE["procnotices"][0], id=f"OP{i:08d}") for i in range(worldbank.PAGE_SIZE)]}
    offsets = []

    def handler(request):
        offsets.append(int(request.url.params["os"]))
        if request.url.params["notice_type_exact"] != "Invitation for Bids":
            return httpx.Response(200, json={"procnotices": []})
        return httpx.Response(200, json=full if len(offsets) == 1 else PAGE)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    notices = list(worldbank.fetch("Ethiopia", since=date(2026, 11, 1), client=client, sleep=lambda _: None))
    assert len(notices) == worldbank.PAGE_SIZE + 2
    assert offsets[:2] == [0, worldbank.PAGE_SIZE]


def test_store_adds_then_updates_without_duplicates(session_factory):
    notices = [worldbank.parse_notice(item) for item in PAGE["procnotices"][:2]]
    with session_factory() as session:
        assert store(session, notices) == {"new": 2, "updated": 0, "unchanged": 0}
        assert store(session, notices) == {"new": 0, "updated": 0, "unchanged": 2}
        notices[0].deadline = datetime(2027, 1, 20, tzinfo=timezone.utc)  # the buyer extended it
        assert store(session, notices) == {"new": 0, "updated": 1, "unchanged": 1}
        assert session.query(Tender).count() == 2
