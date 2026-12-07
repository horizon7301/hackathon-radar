import json

import httpx
from hackathon_radar.config import LLMConfig
from hackathon_radar.llm import LLMFilter, _extract_json_object
from hackathon_radar.models import EventMode, Hackathon


def _sample_hackathons() -> list[Hackathon]:
    return [
        Hackathon(
            source="devpost",
            external_id="1",
            title="Global AI Agents Hack",
            url="https://ai-agents.devpost.com/",
            mode=EventMode.ONLINE,
            prize="$50,000",
            organizer="Cloudflare",
            tags=["AI", "Agents"],
        ),
        Hackathon(
            source="devpost",
            external_id="2",
            title="High School Intro Coding Jam",
            url="https://hs-jam.devpost.com/",
            mode=EventMode.ONLINE,
            prize="",
            organizer="Local Club",
            tags=["Beginner Friendly"],
        ),
        Hackathon(
            source="dorahacks",
            external_id="3",
            title="Shanghai Frontier AI Buildathon",
            url="https://dorahacks.io/hackathon/sh-ai/detail",
            mode=EventMode.IN_PERSON,
            location="Shanghai, China Mainland",
            prize="$20,000 USD",
            organizer="DoraHacks",
            tags=["AI", "Open Source"],
        ),
    ]


def test_extract_json_handles_markdown_fence():
    raw = '```json\n{"reviews": [{"key": "devpost:1", "score": 9}]}\n```'
    parsed = _extract_json_object(raw)
    assert parsed["reviews"][0]["score"] == 9


def test_llm_filter_scores_sorts_and_filters(caplog):
    payload = {
        "reviews": [
            {
                "key": "devpost:1",
                "score": 9,
                "recommend": True,
                "summary_zh": "Cloudflare 主办的全球 AI Agent 黑客松，奖金 5 万美元。",
                "reason_zh": "高度匹配 AI Agent 技术栈，大厂主办且奖金丰厚。",
            },
            {
                "key": "devpost:2",
                "score": 3,
                "recommend": False,
                "summary_zh": "面向高中生的入门编程练习活动，无奖金。",
                "reason_zh": "属于入门学生赛，不符合进阶开发者定位。",
            },
            {
                "key": "dorahacks:3",
                "score": 10,
                "recommend": True,
                "summary_zh": "上海线下前沿 AI 与开源黑客松，奖金 2 万美元。",
                "reason_zh": "中国大陆线下优质 AI 赛事，值得重点参加。",
            },
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == httpx.URL("https://api.deepseek.com/v1/chat/completions")
        assert request.headers["Authorization"] == "Bearer test-key"
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
        )

    cfg = LLMConfig(
        enabled=True,
        api_key="test-key",
        min_score=6,
        batch_size=2,  # Exercises multi-batch execution
        profile_text="偏好 AI Agent 与开源黑客松，过滤纯高中入门赛。",
    )
    llm_filter = LLMFilter(cfg)

    with (
        caplog.at_level("INFO", logger="hackathon_radar.llm"),
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
    ):
        kept, rejected = llm_filter.filter_and_annotate(client, _sample_hackathons())

    # Sorted by score descending: dorahacks:3 (10) -> devpost:1 (9)
    assert [h.unique_key for h in kept] == ["dorahacks:3", "devpost:1"]
    assert kept[0].llm_review is not None and kept[0].llm_review.score == 10
    assert kept[1].llm_review is not None and kept[1].llm_review.score == 9

    assert [h.unique_key for h in rejected] == ["devpost:2"]
    assert rejected[0].llm_review is not None and rejected[0].llm_review.score == 3
    assert "[KEPT 10/10] [dorahacks] Shanghai Frontier AI Buildathon" in caplog.text
    assert "[REJECTED 3/10] [devpost] High School Intro Coding Jam" in caplog.text


def test_llm_filter_fail_open_on_api_error():
    def failing_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    cfg = LLMConfig(enabled=True, api_key="test-key", fail_open=True)
    llm_filter = LLMFilter(cfg)

    with httpx.Client(transport=httpx.MockTransport(failing_handler)) as client:
        kept, rejected = llm_filter.filter_and_annotate(client, _sample_hackathons())

    assert len(kept) == 3
    assert len(rejected) == 0
    assert all(h.llm_review is None for h in kept)
