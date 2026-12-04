from tenderhunt import hunt


def test_round_goes_on_when_a_source_fails(session_factory, monkeypatch):
    def broken(*args, **kwargs):
        raise ConnectionError("down")
        yield  # pragma: no cover

    monkeypatch.setattr(hunt.worldbank, "fetch", broken)
    monkeypatch.setattr(hunt, "gemini_judge", lambda: None)
    sent = []

    class Bot:
        def send(self, chat_id, text, buttons=()):
            sent.append(text)

    monkeypatch.setattr(hunt, "telegram_bot", lambda: Bot())
    with session_factory() as session:
        summary = hunt.run_round(session)
    assert summary["tenders"] == {"error": "ConnectionError"}
    assert summary["alerts"] == {"sent": 0, "failed": 0, "waiting": 0}
