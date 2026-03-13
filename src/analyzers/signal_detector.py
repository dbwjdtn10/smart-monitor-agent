import re
from datetime import datetime, timezone

import structlog

from src.crawlers.base import RawListing

logger = structlog.get_logger()


class SignalDetector:
    """시그널 탐지 — 유즈케이스별 패턴 주입 가능"""

    def __init__(self, patterns: dict[str, list[str]] | None = None):
        """
        Args:
            patterns: {"urgent": [...], "positive": [...]}
                      None이면 기본 중고거래 패턴 사용
        """
        if patterns:
            self.urgent_patterns = patterns.get("urgent", [])
            self.positive_patterns = patterns.get("positive", [])
        else:
            self.urgent_patterns = DEFAULT_URGENT
            self.positive_patterns = DEFAULT_POSITIVE

    def detect_signals(self, listing: RawListing) -> dict:
        """매물에서 시그널 탐지"""
        text = f"{listing.title} {listing.description}".lower()

        urgent_signals = self._find_patterns(text, self.urgent_patterns)
        positive_signals = self._find_patterns(text, self.positive_patterns)

        # 등록 시간 기반 신선도
        freshness_minutes = None
        if listing.posted_at:
            delta = datetime.now(timezone.utc) - listing.posted_at
            freshness_minutes = delta.total_seconds() / 60

        is_fresh = freshness_minutes is not None and freshness_minutes <= 30

        # 종합 시그널 점수 (0-100)
        signal_score = 0
        signal_score += min(len(urgent_signals) * 15, 45)
        signal_score += min(len(positive_signals) * 10, 30)
        if is_fresh:
            signal_score += 25

        tags = []
        if urgent_signals:
            tags.append("급매")
        if positive_signals:
            tags.extend(positive_signals[:3])
        if is_fresh:
            tags.append("신규등록")

        result = {
            "signal_score": min(signal_score, 100),
            "urgent_signals": urgent_signals,
            "condition_signals": positive_signals,
            "is_fresh": is_fresh,
            "freshness_minutes": freshness_minutes,
            "tags": tags,
        }

        logger.info(
            "signal_detector.result",
            title=listing.title[:30],
            signal_score=signal_score,
            urgent=len(urgent_signals),
            positive=len(positive_signals),
        )

        return result

    @staticmethod
    def _find_patterns(text: str, patterns: list[str]) -> list[str]:
        found = []
        for pattern in patterns:
            if re.search(pattern, text):
                found.append(pattern.replace(r"\s*", " ").replace(r"\s+", " "))
        return found


# 기본 패턴 (중고거래)
DEFAULT_URGENT = [
    r"급처", r"급매", r"급히", r"급하게", r"빠른\s*거래",
    r"오늘\s*(중|안에|까지)", r"내일\s*까지", r"바로\s*거래",
    r"이사\s*(정리|때문)", r"네고\s*(가능|환영|대환영)",
    r"떨이", r"손해보고", r"반값", r"출국", r"전역",
    r"정리합니다", r"처분합니다", r"가격\s*인하",
    r"마지막\s*가격", r"더\s*내릴\s*수\s*없",
]

DEFAULT_POSITIVE = [
    r"미개봉", r"새\s*제품", r"풀박", r"풀박스",
    r"S급", r"A급", r"거의\s*새\s*것", r"택포",
    r"보증\s*기간", r"애플케어", r"영수증",
]
