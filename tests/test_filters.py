from hackathon_radar.config import FiltersConfig
from hackathon_radar.filters import FilterPipeline, RuleFilter, is_mainland_china
from hackathon_radar.models import EventMode, Hackathon


def _make(
    *,
    source: str = "devpost",
    mode: EventMode = EventMode.IN_PERSON,
    location: str = "",
    country: str = "",
    country_code: str = "",
    invite_only: bool = False,
    raw_meta: dict | None = None,
) -> Hackathon:
    return Hackathon(
        source=source,
        external_id="1",
        title="Test Hack",
        url="https://example.com/hack",
        mode=mode,
        location=location,
        country=country,
        country_code=country_code,
        invite_only=invite_only,
        raw_meta=raw_meta or {},
    )


def test_mainland_china_positive_cases():
    assert is_mainland_china(_make(location="Shanghai, China"))
    assert is_mainland_china(_make(location="Beijing"))
    assert is_mainland_china(_make(location="中国深圳南山区"))
    assert is_mainland_china(_make(location="Hangzhou, Zhejiang"))
    assert is_mainland_china(_make(location="Xi'an, Shaanxi"))
    assert is_mainland_china(
        _make(source="dorahacks", location="TBA", raw_meta={"venue_country_id": 42})
    )


def test_mainland_china_excludes_hk_tw_mo_and_overseas():
    assert not is_mainland_china(_make(location="Hong Kong, China"))
    assert not is_mainland_china(_make(location="香港科学园"))
    assert not is_mainland_china(_make(location="Taipei, Taiwan"))
    assert not is_mainland_china(_make(location="Macau"))
    assert not is_mainland_china(_make(location="Chinatown, San Francisco, CA"))
    assert not is_mainland_china(_make(location="Manhattan, Kansas", country="United States"))
    assert not is_mainland_china(
        _make(source="dorahacks", location="Seoul", raw_meta={"venue_country_id": 199})
    )
    assert not is_mainland_china(
        _make(source="dorahacks", location="Hong Kong", raw_meta={"venue_country_id": 92})
    )
    assert not is_mainland_china(
        _make(source="dorahacks", location="Taipei", raw_meta={"venue_country_id": 210})
    )


def test_rule_filter_online_and_mainland_only():
    rf = RuleFilter(FiltersConfig())
    items = [
        _make(mode=EventMode.ONLINE, location="Online"),
        _make(mode=EventMode.HYBRID, location="London, UK"),
        _make(mode=EventMode.IN_PERSON, location="Shanghai, China"),
        _make(mode=EventMode.IN_PERSON, location="New York, NY"),
        _make(mode=EventMode.IN_PERSON, location="Hong Kong"),
        _make(mode=EventMode.ONLINE, location="Online", invite_only=True),
    ]
    kept = FilterPipeline([rf]).run(items)
    assert len(kept) == 3
    assert [h.location for h in kept] == ["Online", "London, UK", "Shanghai, China"]
