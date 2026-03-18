"""유즈케이스: 채용공고 모니터링"""

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import BaseCrawler, RawListing
from src.crawlers.saramin import SaraminCrawler
from src.crawlers.wanted import WantedCrawler
from src.usecases.base import BaseUseCase


class JobPostingUseCase(BaseUseCase):
    """채용공고 크롤링 → 조건 필터링 → AI 분석 알림"""

    @property
    def name(self) -> str:
        return "채용공고 모니터링"

    @property
    def mode(self) -> str:
        return "job_posting"

    @property
    def default_keywords(self) -> list[str]:
        return ["백엔드", "프론트엔드", "데이터엔지니어", "AI"]

    def get_crawlers(self) -> list[BaseCrawler]:
        return [WantedCrawler(), SaraminCrawler()]

    def get_signal_patterns(self) -> dict[str, list[str]]:
        return {
            "urgent": [
                r"급구", r"즉시\s*입사", r"긴급\s*채용", r"ASAP",
                r"빠른\s*합류", r"수시\s*채용", r"상시\s*채용",
                r"채용\s*시\s*마감", r"선착순",
            ],
            "positive": [
                r"스톡옵션", r"연봉\s*협의", r"성과급", r"인센티브",
                r"리모트", r"재택", r"유연\s*근무", r"자율\s*출퇴근",
                r"복지\s*포인트", r"식대", r"4\.5일", r"주\s*4",
                r"시리즈\s*[A-D]", r"유니콘", r"상장",
            ],
        }

    @property
    def platform_names(self) -> dict[str, str]:
        return {"wanted": "원티드", "saramin": "사람인"}

    def format_alert(self, listing: RawListing, score: DealScore) -> str:
        tags_str = " ".join(f"#{tag}" for tag in score.tags) if score.tags else ""
        salary = f"{listing.price:,}만원" if listing.price > 0 else "회사 내규"
        market = (
            f"{score.market_price_estimate:,}만원"
            if score.market_price_estimate
            else "시장 평균"
        )
        platform = self.platform_names.get(listing.platform, listing.platform)
        risk = {"low": "🟢", "medium": "🟡", "high": "🔴"}.get(score.risk_level, "⚪")

        msg = (
            f"💼 채용공고 발견! [score: {score.score}/100]\n\n"
            f"🏢 [{listing.title}]\n"
            f"💰 연봉 {salary} (시장 평균 {market})\n"
            f"📍 {listing.location or '위치 미상'} | {platform}\n"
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
