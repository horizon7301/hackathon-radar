from __future__ import annotations

import logging
import re
from typing import Protocol

from hackathon_radar.config import FiltersConfig
from hackathon_radar.models import EventMode, Hackathon

logger = logging.getLogger(__name__)

DORAHACKS_CHINA_MAINLAND_ID = 42

# Explicit exclusions for non-Mainland Chinese regions & common false positives
_EXCLUDED_EN_RE = re.compile(
    r"\b("
    r"hong\s*kong|macau|macao|taiwan|taipei|kaohsiung|taichung|tainan|hsinchu|keelung|taoyuan|"
    r"chinatown|indochina|china\s+grove|little\s+china"
    r")\b",
    re.IGNORECASE,
)
_EXCLUDED_ZH = (
    "香港",
    "澳门",
    "澳門",
    "台湾",
    "臺灣",
    "台北",
    "臺北",
    "高雄",
    "台中",
    "臺中",
    "台南",
    "新竹",
    "桃园",
)

# Mainland China country / provinces / municipalities / major tech cities (English)
_MAINLAND_EN_RE = re.compile(
    r"\b("
    r"china\s+mainland|mainland\s+china|people'?s\s+republic\s+of\s+china|p\.?r\.?\s*china|china|prc|"
    # Municipalities & tier-1/new-tier-1/major cities
    r"beijing|shanghai|shenzhen|guangzhou|hangzhou|chengdu|chongqing|nanjing|wuhan|suzhou|"
    r"xi'?an|xian|tianjin|xiamen|changsha|hefei|qingdao|dalian|ningbo|wuxi|zhengzhou|jinan|"
    r"fuzhou|zhuhai|shenyang|harbin|kunming|guiyang|nanning|taiyuan|shijiazhuang|changchun|"
    r"nanchang|haikou|sanya|foshan|dongguan|wenzhou|changzhou|nantong|quanzhou|shaoxing|"
    r"jiaxing|yantai|weifang|xuzhou|lanzhou|yinchuan|xining|urumqi|hohhot|lhasa|zhongshan|huizhou|"
    # Provinces & autonomous regions
    r"guangdong|zhejiang|jiangsu|sichuan|hubei|hunan|shandong|fujian|henan|hebei|anhui|"
    r"shaanxi|shanxi|liaoning|jilin|heilongjiang|jiangxi|guangxi|yunnan|guizhou|gansu|"
    r"hainan|qinghai|ningxia|xinjiang|tibet|xizang|inner\s+mongolia|neimenggu"
    r")\b",
    re.IGNORECASE,
)

# Mainland China keywords (Chinese)
_MAINLAND_ZH = (
    "中国大陆",
    "中国内地",
    "中国",
    "北京",
    "上海",
    "深圳",
    "广州",
    "杭州",
    "成都",
    "重庆",
    "南京",
    "武汉",
    "苏州",
    "西安",
    "天津",
    "厦门",
    "长沙",
    "合肥",
    "青岛",
    "大连",
    "宁波",
    "无锡",
    "郑州",
    "济南",
    "福州",
    "珠海",
    "沈阳",
    "哈尔滨",
    "昆明",
    "贵阳",
    "南宁",
    "太原",
    "石家庄",
    "长春",
    "南昌",
    "海口",
    "三亚",
    "佛山",
    "东莞",
    "温州",
    "常州",
    "泉州",
    "兰州",
    "乌鲁木齐",
    "广东",
    "浙江",
    "江苏",
    "四川",
    "湖北",
    "湖南",
    "山东",
    "福建",
    "河南",
    "河北",
    "安徽",
    "陕西",
    "山西",
    "辽宁",
    "吉林",
    "黑龙江",
    "江西",
    "广西",
    "云南",
    "贵州",
    "甘肃",
    "海南",
    "青海",
    "宁夏",
    "新疆",
    "西藏",
    "内蒙古",
)


def is_mainland_china(hackathon: Hackathon) -> bool:
    """Return True if an event is located in Mainland China (excluding HK/MO/TW and overseas)."""
    # 1. DoraHacks provides an exact numeric country ID (42 = China Mainland).
    if hackathon.source == "dorahacks":
        country_id = hackathon.raw_meta.get("venue_country_id")
        if country_id is not None:
            return int(country_id) == DORAHACKS_CHINA_MAINLAND_ID

    # 2. Gather structured location text.
    parts = [hackathon.country, hackathon.location]
    venue = hackathon.raw_meta.get("venue_address")
    if isinstance(venue, dict):
        parts.extend(str(venue.get(k) or "") for k in ("city", "state", "country"))
    combined = " ".join(p for p in parts if p).strip()

    # 3. Explicitly reject Hong Kong / Macau / Taiwan and known false positives.
    cc = hackathon.country_code.strip().upper()
    if cc in {"HK", "MO", "TW"}:
        return False
    if combined:
        if any(term in combined for term in _EXCLUDED_ZH):
            return False
        if _EXCLUDED_EN_RE.search(combined):
            return False

    # 4. Positive match by ISO code or Mainland China geographic terms.
    if cc == "CN":
        return True
    if not combined:
        return False
    if any(term in combined for term in _MAINLAND_ZH):
        return True
    return bool(_MAINLAND_EN_RE.search(combined))


class HackathonFilter(Protocol):
    """Composable filter interface (supports future pluggable filters such as LLM scoring)."""

    def apply(self, items: list[Hackathon]) -> list[Hackathon]: ...


class RuleFilter:
    """Deterministic mode & region filter (Online + Mainland China in-person by default)."""

    def __init__(self, config: FiltersConfig) -> None:
        self.config = config
        self._regions = {r.strip().upper() for r in config.in_person_regions}
        self._extra_keywords = [
            kw.strip().lower() for kw in config.extra_location_keywords if kw.strip()
        ]

    def _matches_in_person_region(self, hackathon: Hackathon) -> bool:
        if "ALL" in self._regions:
            return True
        if "NONE" in self._regions and len(self._regions) == 1:
            return False

        if "CN_MAINLAND" in self._regions and is_mainland_china(hackathon):
            return True

        if self._extra_keywords:
            haystack = f"{hackathon.country} {hackathon.location}".lower()
            if any(kw in haystack for kw in self._extra_keywords):
                return True

        return False

    def matches(self, hackathon: Hackathon) -> bool:
        if self.config.exclude_invite_only and hackathon.invite_only:
            return False

        if hackathon.mode == EventMode.ONLINE:
            return self.config.include_online

        if hackathon.mode == EventMode.HYBRID:
            return self.config.include_hybrid or self._matches_in_person_region(hackathon)

        if hackathon.mode == EventMode.IN_PERSON:
            return self._matches_in_person_region(hackathon)

        # Unknown mode: keep only if ALL regions allowed or explicitly in an allowed region.
        return self._matches_in_person_region(hackathon)

    def apply(self, items: list[Hackathon]) -> list[Hackathon]:
        kept = [h for h in items if self.matches(h)]
        logger.info("RuleFilter kept %d / %d hackathons", len(kept), len(items))
        return kept


class FilterPipeline:
    """Runs an ordered chain of HackathonFilter stages."""

    def __init__(self, stages: list[HackathonFilter]) -> None:
        self.stages = stages

    def run(self, items: list[Hackathon]) -> list[Hackathon]:
        current = list(items)
        for stage in self.stages:
            current = stage.apply(current)
            if not current:
                break
        return current
