from datetime import UTC, datetime

from hackathon_radar.models import EventMode, Hackathon
from hackathon_radar.storage import HackathonStorage


def test_storage_incremental_and_cross_platform_dedup(tmp_path):
    db = HackathonStorage(tmp_path / "test.db")
    assert db.is_empty()

    h_devpost = Hackathon(
        source="devpost",
        external_id="101",
        title="Global AI Hack 2027",
        url="https://global-ai-hack.devpost.com/",
        mode=EventMode.ONLINE,
        date_display="Jan 10 - 12, 2027",
        external_website="https://globalaihack.io/",
    )
    h_mlh_same_title = Hackathon(
        source="mlh",
        external_id="mlh-uuid-1",
        title="Global AI Hack 2027!",
        url="https://globalaihack.io/",
        mode=EventMode.ONLINE,
        starts_at=datetime(2027, 1, 10, tzinfo=UTC),
        external_website="https://globalaihack.io/",
    )
    h_unique = Hackathon(
        source="dorahacks",
        external_id="500",
        title="Quantum Builders",
        url="https://dorahacks.io/hackathon/quantum/detail",
        mode=EventMode.ONLINE,
        starts_at=datetime(2027, 2, 1, tzinfo=UTC),
    )

    new_first = db.filter_new([h_devpost, h_mlh_same_title, h_unique])
    assert [h.unique_key for h in new_first] == ["devpost:101", "dorahacks:500"]

    db.mark_seen(new_first, notified=True)
    assert not db.is_empty()
    assert db.stats()["total"] == 2

    # Second run should ignore all previously seen & cross-platform duplicates
    assert db.filter_new([h_devpost, h_mlh_same_title, h_unique]) == []
