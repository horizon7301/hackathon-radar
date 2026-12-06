from hackathon_radar.models import EventMode, Hackathon, LLMReview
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


def test_digest_and_discord_embed_with_llm_review():
    h = Hackathon(
        source="devpost",
        external_id="99",
        title="Next-Gen Agent Challenge",
        url="https://agent-challenge.devpost.com/",
        mode=EventMode.ONLINE,
        prize="$50,000",
        llm_review=LLMReview(
            score=9,
            recommend=True,
            summary_zh="聚焦多智能体协作的全球线上黑客松。",
            reason_zh="高度契合 AI Agent 技术栈，奖金丰厚。",
            model="deepseek-chat",
        ),
    )

    md = format_digest_markdown([h])
    assert "🔥 [9/10]" in md
    assert "聚焦多智能体协作的全球线上黑客松" in md
    assert "高度契合 AI Agent 技术栈" in md

    embed = build_hackathon_embed(h)
    assert embed["title"].startswith("🔥 [9/10] Next-Gen Agent Challenge")
    assert "中文速览" in embed["description"]
    assert "推荐理由" in embed["description"]
    assert "AI 匹配 9/10" in embed["footer"]["text"]
