from hackathon_radar.models import EventMode, Hackathon
from hackathon_radar.notifiers.base import format_digest_markdown, format_digest_title
from hackathon_radar.notifiers.discord import build_hackathon_embed


def test_digest_markdown_and_discord_embed():
    items = [
        Hackathon(
            source="devpost",
            external_id="1",
            title="Open Agents Hack",
            url="https://open-agents.devpost.com/",
            mode=EventMode.ONLINE,
            location="Online",
            prize="$25,000",
            date_display="Jan 10 - 20, 2027",
            organizer="OpenAI Community",
            tags=["AI", "Agents"],
        ),
        Hackathon(
            source="dorahacks",
            external_id="2",
            title="Shanghai Web3 & AI Summit Hack",
            url="https://dorahacks.io/hackathon/shanghai/detail",
            mode=EventMode.IN_PERSON,
            location="Shanghai, China Mainland",
            prize="$10,000 USD",
            date_display="2027-02-01 ~ 2027-02-03",
            tags=["AI", "Web3"],
        ),
    ]

    title = format_digest_title(items)
    assert "2 场" in title
    assert "Devpost" in title and "DoraHacks" in title

    md = format_digest_markdown(items)
    assert "[Open Agents Hack](https://open-agents.devpost.com/)" in md
    assert "$25,000" in md
    assert "线下 · Shanghai, China Mainland" in md

    embed = build_hackathon_embed(items[0])
    assert embed["title"] == "Open Agents Hack"
    assert embed["url"] == "https://open-agents.devpost.com/"
    assert any(f["name"] == "奖金池" and f["value"] == "$25,000" for f in embed["fields"])
