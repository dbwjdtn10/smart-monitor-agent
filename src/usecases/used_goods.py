"""유즈케이스: 중고거래 급매물 스나이핑"""

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import BaseCrawler, RawListing
from src.crawlers.bunjang import BunjangCrawler
from src.crawlers.danggeun import DanggeunCrawler
from src.crawlers.junggo import JunggoCrawler
from src.usecases.base import BaseUseCase


class UsedGoodsUseCase(BaseUseCase):
    """중고거래 급매물 모니터링"""

    @property
    def name(self) -> str:
        return "중고거래 급매물 모니터링"

    @property
    def mode(self) -> str:
        return "used_goods"

    @property
    def default_keywords(self) -> list[str]:
        return ["맥북", "아이폰", "PS5", "닌텐도"]

    def get_crawlers(self) -> list[BaseCrawler]:
        return [DanggeunCrawler(), BunjangCrawler(), JunggoCrawler()]

    def get_signal_patterns(self) -> dict[str, list[str]]:
        return {
            "urgent": [
                r"급처", r"급매", r"급히", r"급하게", r"빠른\s*거래",
                r"오늘\s*(중|안에|까지)", r"내일\s*까지", r"바로\s*거래",
                r"이사\s*(정리|때문)", r"네고\s*(가능|환영|대환영)",
                r"떨이", r"손해보고", r"반값", r"출국", r"전역",
                r"정리합니다", r"처분합니다", r"가격\s*인하",
            ],
            "positive": [
                r"미개봉", r"새\s*제품", r"풀박", r"풀박스",
                r"S급", r"A급", r"거의\s*새\s*것", r"택포",
                r"보증\s*기간", r"애플케어", r"영수증",
            ],
        }

    @property
    def platform_names(self) -> dict[str, str]:
        return {"danggeun": "당근마켓", "bunjang": "번개장터", "junggo": "중고나라"}

    def format_alert(self, listing: RawListing, score: DealScore) -> str:
        tags_str = " ".join(f"#{tag}" for tag in score.tags) if score.tags else ""
        price = f"{listing.price:,}원"
        market = (
            f"{score.market_price_estimate:,}원"
            if score.market_price_estimate
            else "추정 불가"
        )
        discount = f"-{score.discount_rate:.0%}" if score.discount_rate > 0 else ""
        platform = self.platform_names.get(listing.platform, listing.platform)
        risk = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(score.risk_level, "⚪")

        msg = (
            f"🔥 급매 발견! [score: {score.score}/100]\n\n"
            f"📦 [{listing.title}]\n"
            f"💰 {price} (시세 {market}, {discount})\n"
            f"📍 {listing.location or '지역 미상'} | {platform}\n"
        )
        if listing.posted_at:
            msg += f"⏰ {listing.posted_at.strftime('%Y-%m-%d %H:%M')} 등록\n"
        if tags_str:
            msg += f"\n🏷️ {tags_str}\n"
        msg += f"{risk} 리스크: {score.risk_level}\n"
        if score.reasoning:
            msg += f"💡 {score.reasoning}\n"
        msg += f"\n🔗 바로가기: {listing.url}"
        return msg
