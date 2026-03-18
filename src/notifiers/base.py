from abc import ABC, abstractmethod

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing


class BaseNotifier(ABC):
    """알림 발송 추상 클래스"""

    @abstractmethod
    async def send_deal_alert(
        self, listing: RawListing, score: DealScore, message: str | None = None
    ) -> bool:
        """알림 발송. message가 있으면 그대로, 없으면 기본 포맷 사용."""
        ...

    @abstractmethod
    async def send_text(self, text: str) -> bool:
        """단순 텍스트 메시지 발송."""
        ...

    def format_deal_message(self, listing: RawListing, score: DealScore) -> str:
        """기본 알림 메시지 포맷 (유즈케이스별 format_alert이 우선)"""
        tags_str = " ".join(f"#{tag}" for tag in score.tags) if score.tags else ""
        price_formatted = f"{listing.price:,}원"
        market_price = (
            f"{score.market_price_estimate:,}원"
            if score.market_price_estimate
            else "추정 불가"
        )
        discount = f"-{score.discount_rate:.0%}" if score.discount_rate > 0 else ""
        risk_emoji = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(score.risk_level, "⚪")

        msg = (
            f"🔔 알림 [score: {score.score}/100]\n\n"
            f"📦 [{listing.title}]\n"
            f"💰 {price_formatted} (시세 {market_price}, {discount})\n"
            f"📍 {listing.location or '미상'} | {listing.platform}\n"
        )
        if listing.posted_at:
            msg += f"⏰ {listing.posted_at.strftime('%Y-%m-%d %H:%M')} 등록\n"
        if tags_str:
            msg += f"\n🏷️ {tags_str}\n"
        msg += f"{risk_emoji} 리스크: {score.risk_level}\n"
        if score.reasoning:
            msg += f"💡 {score.reasoning}\n"
        msg += f"\n🔗 바로가기: {listing.url}"
        return msg
