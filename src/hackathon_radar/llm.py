from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from hackathon_radar.config import LLMConfig
from hackathon_radar.models import Hackathon, LLMReview

logger = logging.getLogger(__name__)

_DEFAULT_PROFILE = (
    "通用开发者视角：优先推荐奖金明确、主办方知名、技术主题清晰"
    "（如 AI/Agent、开发者工具、全栈应用、开源生态）且面向大众开放的高质量黑客松；"
    "对无明确奖金、主办方不明或纯校园入门练习类活动给较低分数。"
)

_SYSTEM_PROMPT = """你是一位资深的黑客松参赛顾问，负责根据用户的个人偏好对候选黑客松进行快速评估、
打分并生成中文速览。

请严格按照以下 JSON 格式返回结果，不要输出任何额外解释文本：
{
  "reviews": [
    {
      "key": "与输入完全一致的 key",
      "score": 1到10之间的整数,
      "recommend": true或false,
      "summary_zh": "一句话中文概括比赛主题、面向方向与看点（不超过45字）",
      "reason_zh": "结合用户偏好说明推荐理由或不推荐原因（不超过55字）"
    }
  ]
}

评分参考标准：
- 9-10分：与用户技术栈、兴趣方向或奖金期望高度契合，强烈建议参加
- 7-8分：匹配度较高，值得重点关注
- 5-6分：一般匹配，有部分亮点但非核心方向
- 1-4分：明显不符合用户偏好、属于用户想屏蔽的类型，或质量偏低/纯新手练习赛"""

_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_object(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    m = _CODE_FENCE_RE.search(cleaned)
    if m:
        return json.loads(m.group(1))

    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(cleaned[start : end + 1])

    raise ValueError(f"Could not parse JSON object from LLM response: {cleaned[:200]}")


def _serialize_hackathon(h: Hackathon) -> dict[str, Any]:
    return {
        "key": h.unique_key,
        "source": h.source,
        "title": h.title,
        "mode": h.mode.value,
        "location": h.location or "Online",
        "prize": h.prize or "未标明",
        "date": h.date_display or "未标明",
        "organizer": h.organizer or "未知",
        "tags": h.tags[:8],
        "url": h.url,
    }


def _clamp_score(value: Any) -> int:
    try:
        num = int(round(float(value)))
    except (TypeError, ValueError):
        return 5
    return max(1, min(10, num))


class LLMFilter:
    """OpenAI-compatible batched LLM evaluator and personalized score filter."""

    def __init__(self, config: LLMConfig) -> None:
        self.config = config

    @property
    def endpoint(self) -> str:
        return f"{self.config.base_url.rstrip('/')}/chat/completions"

    def _build_user_prompt(self, batch: list[Hackathon]) -> str:
        profile = self.config.profile_text.strip() or _DEFAULT_PROFILE
        items_json = json.dumps(
            [_serialize_hackathon(h) for h in batch],
            ensure_ascii=False,
            indent=2,
        )
        return (
            f"## 用户参赛偏好\n{profile}\n\n"
            f"## 候选黑客松列表（共 {len(batch)} 场，请逐一返回对应 key 的评估）\n"
            f"{items_json}"
        )

    def _evaluate_batch(
        self,
        client: httpx.Client,
        batch: list[Hackathon],
    ) -> dict[str, LLMReview]:
        payload: dict[str, Any] = {
            "model": self.config.model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": self._build_user_prompt(batch)},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

        resp = client.post(
            self.endpoint,
            headers=headers,
            json=payload,
            timeout=self.config.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise ValueError(f"Empty choices in LLM response: {data}")
        content = str(choices[0].get("message", {}).get("content") or "")
        parsed = _extract_json_object(content)

        reviews_raw = parsed.get("reviews")
        if not isinstance(reviews_raw, list):
            raise ValueError(f"Missing 'reviews' list in LLM JSON: {parsed}")

        reviews: dict[str, LLMReview] = {}
        for entry in reviews_raw:
            if not isinstance(entry, dict):
                continue
            key = str(entry.get("key") or "").strip()
            if not key:
                continue
            score = _clamp_score(entry.get("score"))
            reviews[key] = LLMReview(
                score=score,
                recommend=bool(entry.get("recommend", score >= self.config.min_score)),
                summary_zh=str(entry.get("summary_zh") or "").strip(),
                reason_zh=str(entry.get("reason_zh") or "").strip(),
                model=self.config.model,
            )
        return reviews

    def filter_and_annotate(
        self,
        client: httpx.Client,
        items: list[Hackathon],
    ) -> tuple[list[Hackathon], list[Hackathon]]:
        """Evaluate hackathons in batches and return `(kept, rejected)`.

        Each evaluated hackathon has `h.llm_review` populated in-place.
        """
        if not items:
            return [], []

        kept: list[Hackathon] = []
        rejected: list[Hackathon] = []
        batch_size = max(1, self.config.batch_size)

        for i in range(0, len(items), batch_size):
            batch = items[i : i + batch_size]
            reviews: dict[str, LLMReview] | None = None

            for attempt in range(2):
                try:
                    reviews = self._evaluate_batch(client, batch)
                    break
                except Exception:
                    if attempt == 0:
                        logger.warning(
                            "[llm] batch %d failed on attempt 1, retrying...",
                            i // batch_size + 1,
                        )
                    else:
                        logger.exception(
                            "[llm] batch %d failed after retry (fail_open=%s)",
                            i // batch_size + 1,
                            self.config.fail_open,
                        )

            if reviews is None:
                if self.config.fail_open:
                    kept.extend(batch)
                else:
                    rejected.extend(batch)
                continue

            for h in batch:
                review = reviews.get(h.unique_key)
                if review is None:
                    logger.warning(
                        "[llm] missing review for %s (fail_open=%s)",
                        h.unique_key,
                        self.config.fail_open,
                    )
                    if self.config.fail_open:
                        kept.append(h)
                    else:
                        rejected.append(h)
                    continue

                h.llm_review = review
                is_kept = review.score >= self.config.min_score
                decision = "KEPT" if is_kept else "REJECTED"
                logger.info(
                    "[llm] [%s %d/10] [%s] %s | 理由: %s | %s",
                    decision,
                    review.score,
                    h.source,
                    h.title,
                    review.reason_zh or review.summary_zh or "无",
                    h.url,
                )
                if is_kept:
                    kept.append(h)
                else:
                    rejected.append(h)

        # Sort highest AI match score first; un-scored fail-open items go after scored ones
        kept.sort(
            key=lambda h: h.llm_review.score if h.llm_review is not None else -1,
            reverse=True,
        )
        logger.info(
            "[llm] evaluated %d new hackathons (model=%s, min_score=%d): kept=%d, rejected=%d",
            len(items),
            self.config.model,
            self.config.min_score,
            len(kept),
            len(rejected),
        )
        return kept, rejected
