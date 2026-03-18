"""유즈케이스: 해외직구 가격 추적"""

from src.analyzers.deal_scorer import DealScore
from src.crawlers.aliexpress import AliExpressCrawler
from src.crawlers.amazon import AmazonCrawler
from src.crawlers.base import BaseCrawler, RawListing
from src.usecases.base import BaseUseCase


class PriceTrackerUseCase(BaseUseCase):
    """해외직구 가격 추적 → 최저가 알림"""

    @property
    def name(self) -> str:
        return "해외직구 가격 추적"

    @property
    def mode(self) -> str:
        return "price_tracker"

    @property
    def default_keywords(self) -> list[str]:
        return ["airpods", "macbook", "PS5", "nintendo switch"]

    def get_crawlers(self) -> list[BaseCrawler]:
        return [AmazonCrawler(), AliExpressCrawler()]

    def get_signal_patterns(self) -> dict[str, list[str]]:
        return {
            "urgent": [
                r"lightning\s*deal", r"flash\s*sale", r"limited\s*time",
                r"today\s*only", r"특가", r"한정\s*수량", r"쿠폰",
                r"할인", r"세일", r"deal\s*of", r"clearance",
                r"black\s*friday", r"prime\s*day",
            ],
            "positive": [
                r"free\s*shipping", r"무료\s*배송", r"직배송",
                r"amazon\s*choice", r"best\s*seller", r"top\s*rated",
                r"보증", r"warranty", r"정품", r"official",
            ],
        }

    @property
    def platform_names(self) -> dict[str, str]:
        return {"amazon": "Amazon", "aliexpress": "AliExpress"}

    def format_alert(self, listing: RawListing, score: DealScore) -> str:
        tags_str = " ".join(f"#{tag}" for tag in score.tags) if score.tags else ""
        price = f"${listing.price / 100:,.2f}" if listing.price > 0 else "가격 확인 필요"
        domestic = (
            f"{score.market_price_estimate:,}원"
            if score.market_price_estimate
            else "국내가 미상"
        )
        discount = f"-{score.discount_rate:.0%}" if score.discount_rate > 0 else ""
        platform = self.platform_names.get(listing.platform, listing.platform)
        risk = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(score.risk_level, "⚪")

        msg = (
            f"🛒 최저가 발견! [score: {score.score}/100]\n\n"
            f"📦 [{listing.title}]\n"
            f"💵 해외가 {price} (국내가 {domestic}, {discount})\n"
            f"🌍 {platform}\n"
        )
        if listing.posted_at:
            msg += f"⏰ {listing.posted_at.strftime('%Y-%m-%d %H:%M')} 갱신\n"
        if tags_str:
            msg += f"\n🏷️ {tags_str}\n"
        msg += f"{risk} 리스크: {score.risk_level} (관세/배송 고려)\n"
        if score.reasoning:
            msg += f"💡 {score.reasoning}\n"
        msg += f"\n🔗 바로가기: {listing.url}"
        return msg
