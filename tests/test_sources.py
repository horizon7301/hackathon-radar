from hackathon_radar.models import EventMode
from hackathon_radar.sources.devpost import DevpostSource
from hackathon_radar.sources.dorahacks import DoraHacksSource
from hackathon_radar.sources.mlh import MLHSource, extract_inertia_page


def test_devpost_parse_online_and_in_person():
    online_item = {
        "id": 32326,
        "title": "Minimalist Hack",
        "displayed_location": {"icon": "globe", "location": "Online"},
        "open_state": "open",
        "url": "https://minimum-hack.devpost.com/",
        "time_left_to_submission": "1 day left",
        "submission_period_dates": "Dec 05 - 07, 2026",
        "themes": [{"id": 23, "name": "AI"}, {"id": 4, "name": "Gaming"}],
        "prize_amount": "$<span data-currency-value>10,000</span>",
        "organization_name": "TestOrg",
        "invite_only": False,
    }
    h = DevpostSource.parse_item(online_item)
    assert h is not None
    assert h.source == "devpost"
    assert h.mode == EventMode.ONLINE
    assert h.prize == "$10,000"
    assert h.tags == ["AI", "Gaming"]
    assert "Dec 05 - 07, 2026" in h.date_display

    irl_item = {
        **online_item,
        "id": 99999,
        "displayed_location": {"icon": "map-marker-alt", "location": "Shanghai, China"},
        "prize_amount": "$<span data-currency-value>0</span>",
    }
    h2 = DevpostSource.parse_item(irl_item)
    assert h2 is not None
    assert h2.mode == EventMode.IN_PERSON
    assert h2.location == "Shanghai, China"
    assert h2.prize == ""


def test_dorahacks_parse_virtual_and_irl_china():
    virtual_item = {
        "id": 2442,
        "uname": "qday",
        "title": "Aevum Builder Challenge #1",
        "ecosystem": "Solidity,Foundry",
        "tags": "AI,Payments",
        "visibility": 0,
        "owner": {"id": 16264, "name": "QDay"},
        "timeline_start": 1793772000,
        "timeline_end": 1796976000,
        "venue_form": "Virtual",
        "venue_country_id": None,
        "bonus_price": 1500,
        "bonus_token": "USD",
    }
    h = DoraHacksSource.parse_item(virtual_item, default_status="ongoing")
    assert h is not None
    assert h.mode == EventMode.ONLINE
    assert h.url == "https://dorahacks.io/hackathon/qday/detail"
    assert h.prize == "$1,500 USD"
    assert "AI" in h.tags and "Solidity" in h.tags

    irl_cn = {
        **virtual_item,
        "id": 2499,
        "uname": "shanghai-hack",
        "venue_form": "IRL",
        "venue_country_id": 42,
        "venue_name": "Zhangjiang Science Hall",
        "venue_address": "Shanghai",
    }
    h2 = DoraHacksSource.parse_item(irl_cn)
    assert h2 is not None
    assert h2.mode == EventMode.IN_PERSON
    assert h2.country_code == "CN"
    assert "China Mainland" in h2.location


def test_mlh_extract_and_parse():
    sample_html = (
        '<html><body><script data-page="app" type="application/json">'
        '{"props":{"upcomingEvents":[{"id":"abc-1","slug":"hack-global","name":"Hack Global",'
        '"status":"upcoming","startsAt":"2027-01-10T00:00:00Z","endsAt":"2027-01-12T00:00:00Z",'
        '"url":"/events/hack-global","location":"Everywhere","formatType":"digital",'
        '"formatLabel":"Digital Only","websiteUrl":"https://hackglobal.org/",'
        '"customFields":{"hackathon_focus":["AI","Software"]},"venueAddress":{}}]}}'
        "</script></body></html>"
    )
    page = extract_inertia_page(sample_html)
    events = page["props"]["upcomingEvents"]
    assert len(events) == 1
    h = MLHSource.parse_item(events[0], season=2027)
    assert h is not None
    assert h.source == "mlh"
    assert h.mode == EventMode.ONLINE
    assert h.url == "https://hackglobal.org/"
    assert h.tags == ["AI", "Software"]
    assert h.date_display == "2027-01-10 ~ 2027-01-12"
