from datetime import date

from tenderhunt.models import Company, Tender
from tenderhunt.profiles import screen, term_pattern


def tender(title, *, text="", category="goods", location=None, published=date(2026, 12, 1)):
    return Tender(source="t", source_id=title, url="u", title=title, notice_type="Invitation for Bids",
                  category=category, location=location, text=text, published_on=published)


def company(**overrides):
    values = dict(name="Acme", description="We supply IT equipment", keywords=["laptop"], exclude=[],
                  categories=[], regions=[], edit_token_hash="x")
    values.update(overrides)
    return Company(**values)


def test_term_pattern_takes_plurals_and_whole_words_only():
    assert term_pattern("laptop").search("Supply of Laptops")
    assert term_pattern("battery").search("lithium batteries")
    assert term_pattern("solar panel").search("solar-panels for clinics")
    assert not term_pattern("cat").search("education")
    assert not term_pattern("ict").search("district office")


def test_screen_ranks_title_matches_above_text_matches():
    tenders = [tender("Office furniture", text="Includes one laptop stand"), tender("Supply of laptops and printers")]
    found = screen(company(keywords=["laptop", "printer"]), tenders)
    assert [c.tender.title for c in found] == ["Supply of laptops and printers", "Office furniture"]
    assert found[0].matched == ["laptop", "printer"] and found[0].score == 6
    assert found[1].score == 1


def test_screen_drops_excluded_words_and_other_categories():
    tenders = [tender("Laptops (used, refurbished)"), tender("Laptop repair services", category="non-consulting services")]
    assert screen(company(exclude=["refurbished"], categories=["goods"]), tenders) == []


def test_screen_keeps_only_the_company_regions_when_set():
    tenders = [tender("Laptops for schools", location="Amhara Region, Ethiopia"), tender("Laptops for Hawassa", text="Sidama")]
    found = screen(company(regions=["Amhara"]), tenders)
    assert [c.tender.title for c in found] == ["Laptops for schools"]
    assert len(screen(company(), tenders)) == 2


PROFILE = {
    "name": "Abebe Solar PLC",
    "description": "We supply and install solar panels, batteries and inverters.",
    "keywords": [" Solar Panel", "inverter", "solar panel", ""],
    "exclude": ["consultancy"],
    "categories": ["goods", "works"],
    "regions": ["Amhara"],
}


def test_profile_options(client):
    options = client.get("/profile-options").json()
    assert "consulting services" in options["categories"] and "Oromia" in options["regions"]


def test_create_profile_returns_edit_key_once(client):
    created = client.post("/companies", json=PROFILE)
    assert created.status_code == 201
    body = created.json()
    assert body["keywords"] == ["solar panel", "inverter"]  # tidied: trimmed, lower-case, no repeats or empties
    assert len(body["edit_token"]) > 20
    shown = client.get(f"/companies/{body['id']}").json()
    assert shown["name"] == "Abebe Solar PLC" and "edit_token" not in shown


def test_profile_validation(client):
    assert client.post("/companies", json={**PROFILE, "keywords": [" "]}).status_code == 422
    assert client.post("/companies", json={**PROFILE, "regions": ["Mars"]}).status_code == 422
    assert client.post("/companies", json={**PROFILE, "categories": ["food"]}).status_code == 422


def test_update_and_delete_need_the_edit_key(client):
    body = client.post("/companies", json=PROFILE).json()
    url, key = f"/companies/{body['id']}", body["edit_token"]
    changed = {**PROFILE, "regions": []}
    assert client.put(url, json=changed).status_code == 403
    assert client.put(url, json=changed, headers={"X-Edit-Token": "wrong"}).status_code == 403
    updated = client.put(url, json=changed, headers={"X-Edit-Token": key})
    assert updated.status_code == 200 and updated.json()["regions"] == []
    assert client.delete(url, headers={"X-Edit-Token": "wrong"}).status_code == 403
    assert client.delete(url, headers={"X-Edit-Token": key}).status_code == 204
    assert client.get(url).status_code == 404


def test_candidates_for_a_profile(client, session_factory):
    from datetime import datetime, timedelta, timezone

    soon = datetime.now(timezone.utc) + timedelta(days=10)
    with session_factory() as session:
        session.add_all([
            Tender(source="t", source_id="1", url="u", title="Supply and installation of solar panels",
                   notice_type="Invitation for Bids", category="goods", location="Amhara Region", deadline=soon),
            Tender(source="t", source_id="2", url="u", title="Consultancy for solar panel design",
                   notice_type="Request for Expression of Interest", category="goods", location="Amhara", deadline=soon),
            Tender(source="t", source_id="3", url="u", title="Solar panels, closed", notice_type="Invitation for Bids",
                   category="goods", location="Amhara", deadline=datetime.now(timezone.utc) - timedelta(days=1)),
        ])
        session.commit()
    body = client.post("/companies", json=PROFILE).json()
    found = client.get(f"/companies/{body['id']}/candidates").json()
    assert [c["tender"]["title"] for c in found] == ["Supply and installation of solar panels"]
    assert found[0]["matched"] == ["solar panel"]
