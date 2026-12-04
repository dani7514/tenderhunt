from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from tenderhunt.main import get_bot
from tenderhunt.models import Company, Match, TelegramLink, Tender
from tenderhunt.telegram import LINK_VALID_FOR, alert_text, handle_update, new_link_code, send_alerts

NOW = datetime(2026, 12, 5, 9, tzinfo=timezone.utc)
VERSION = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FakeBot:
    def __init__(self, fail_for: set[str] = frozenset()):
        self.sent: list[tuple[int, str, list]] = []
        self.fail_for = fail_for

    def send(self, chat_id, text, buttons=()):
        if any(word in text for word in self.fail_for):
            raise RuntimeError("blocked")
        self.sent.append((chat_id, text, list(buttons)))


def message(text, chat_id=111, chat_type="private"):
    return {"update_id": 1, "message": {"chat": {"id": chat_id, "type": chat_type}, "text": text}}


def setup(session, titles=("Supply of <laptops> & desktops", "Laptop bags", "Laptop repair"),
          verdicts=("fit", "maybe", "no")):
    company = Company(name="Acme & Sons", description="We supply laptops.", keywords=["laptop"],
                      edit_token_hash="x", updated_at=VERSION)
    session.add(company)
    session.flush()
    for i, (title, verdict) in enumerate(zip(titles, verdicts)):
        tender = Tender(source="t", source_id=str(i), url=f"https://example.org/{i}", title=title,
                        notice_type="Invitation for Bids", category="goods", buyer="Example Bureau",
                        deadline=NOW + timedelta(days=10), deadline_note="05:00 local time")
        session.add(tender)
        session.flush()
        session.add(Match(company_id=company.id, tender_id=tender.id, verdict=verdict, reason=f"Because {i}",
                          score=10 - i, matched=["laptop"], model="m", profile_version=VERSION))
    session.commit()
    return company


def test_alert_text_escapes_html():
    company = Company(name="A & B")
    tender = Tender(title="Pumps <lot 1>", notice_type="Invitation for Bids", category="goods", buyer=None,
                    deadline=datetime(2027, 1, 11, tzinfo=timezone.utc), deadline_note="05:00 local time")
    text = alert_text(company, tender, Match(verdict="fit", reason="Fits <well>"))
    assert "A &amp; B" in text and "Pumps &lt;lot 1&gt;" in text and "Fits &lt;well&gt;" in text
    assert "11 Jan 2027, 05:00 local time" in text and "✅ Good fit" in text


def test_link_with_a_code_then_matches_and_stop(session_factory):
    bot = FakeBot()
    with session_factory() as session:
        company = setup(session)
        code, expires = new_link_code(session, company, now=NOW)
        assert expires == NOW + LINK_VALID_FOR

        handle_update(session, bot, message(f"/start {code}"), now=NOW)
        assert session.get(TelegramLink, company.id).chat_id == 111
        assert "Connected" in bot.sent[-1][1] and "2 open tenders already fit" in bot.sent[-1][1]

        handle_update(session, bot, message(f"/start {code}", chat_id=222), now=NOW)  # used once only
        assert "not valid" in bot.sent[-1][1] and session.get(TelegramLink, company.id).chat_id == 111

        bot.sent.clear()
        handle_update(session, bot, message("/matches"), now=NOW)
        assert [text.splitlines()[2] for _, text, _ in bot.sent] == [
            "<b>Supply of &lt;laptops&gt; &amp; desktops</b>", "<b>Laptop bags</b>"]
        assert bot.sent[0][2] == [("Open the notice", "https://example.org/0")]
        # Shown by /matches: not sent again as alerts.
        assert send_alerts(session, bot, per_company=5, now=NOW)["sent"] == 0

        handle_update(session, bot, message("/stop"), now=NOW)
        assert session.get(TelegramLink, company.id) is None and "stopped" in bot.sent[-1][1]
        handle_update(session, bot, message("/matches"), now=NOW)
        assert "not connected" in bot.sent[-1][1]


def test_expired_code_and_other_messages(session_factory):
    bot = FakeBot()
    with session_factory() as session:
        company = setup(session)
        code, _ = new_link_code(session, company, now=NOW - LINK_VALID_FOR - timedelta(minutes=1))
        handle_update(session, bot, message(f"/start {code}"), now=NOW)
        assert "not valid" in bot.sent[-1][1] and session.get(TelegramLink, company.id) is None

        handle_update(session, bot, message("/start"), now=NOW)
        assert "Connect Telegram" in bot.sent[-1][1]
        handle_update(session, bot, message("/dance"), now=NOW)
        assert "don't know" in bot.sent[-1][1]
        count = len(bot.sent)
        handle_update(session, bot, message("/matches", chat_type="group"), now=NOW)  # groups are ignored
        handle_update(session, bot, message("hello"), now=NOW)
        handle_update(session, bot, {"update_id": 2, "edited_message": {}}, now=NOW)
        assert len(bot.sent) == count


def test_alerts_once_with_a_cap_and_retry_after_failure(session_factory):
    with session_factory() as session:
        company = setup(session, titles=("Laptops A", "Laptops B", "Laptops C"), verdicts=("fit", "fit", "maybe"))
        session.add(TelegramLink(company_id=company.id, chat_id=111))
        session.commit()

        bot = FakeBot(fail_for={"Laptops B"})
        assert send_alerts(session, bot, per_company=2, now=NOW) == {"sent": 1, "failed": 1, "waiting": 1}
        assert "1 more new tenders" in bot.sent[-1][1]

        bot = FakeBot()
        assert send_alerts(session, bot, per_company=5, now=NOW) == {"sent": 2, "failed": 0, "waiting": 0}
        assert send_alerts(session, bot, per_company=5, now=NOW)["sent"] == 0


def test_alerts_skip_closed_tenders_and_old_profile_versions(session_factory):
    with session_factory() as session:
        company = setup(session, titles=("Laptops A", "Laptops B"), verdicts=("fit", "fit"))
        session.add(TelegramLink(company_id=company.id, chat_id=111))
        first = session.query(Tender).filter_by(title="Laptops A").one()
        first.deadline = NOW - timedelta(hours=1)
        session.commit()
        bot = FakeBot()
        assert send_alerts(session, bot, per_company=5, now=NOW)["sent"] == 1
        company.updated_at = NOW  # edited: old verdicts wait for the next judging
        session.commit()
        session.query(Match).update({"notified_at": None})
        session.commit()
        assert send_alerts(session, bot, per_company=5, now=NOW)["sent"] == 0


PROFILE = {"name": "Acme PLC", "description": "We supply laptops and desktops.", "keywords": ["laptop"]}


def test_link_endpoint_and_status(client):
    made = client.post("/companies", json=PROFILE).json()
    url = f"/companies/{made['id']}"
    assert client.post(f"{url}/telegram-link").status_code == 403
    link = client.post(f"{url}/telegram-link", headers={"X-Edit-Token": made["edit_token"]}).json()
    parsed = urlparse(link["url"])
    assert (parsed.netloc, parsed.path) == ("t.me", "/tenderhunt_et_bot")
    assert len(parse_qs(parsed.query)["start"][0]) <= 64
    assert client.get(f"{url}/telegram").json() == {"connected": False, "linked_at": None}


def test_webhook_needs_the_secret(client, monkeypatch):
    bot = FakeBot()
    client.app.dependency_overrides[get_bot] = lambda: bot
    assert client.post("/telegram/webhook", json=message("/help")).status_code == 404  # no secret configured

    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "s3cret")
    from tenderhunt.config import get_settings
    get_settings.cache_clear()
    assert client.post("/telegram/webhook", json=message("/help")).status_code == 403
    assert client.post("/telegram/webhook", json=message("/help"),
                       headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"}).status_code == 403
    ok = client.post("/telegram/webhook", json=message("/help"), headers={"X-Telegram-Bot-Api-Secret-Token": "s3cret"})
    assert ok.status_code == 200 and "Commands" in bot.sent[-1][1]
