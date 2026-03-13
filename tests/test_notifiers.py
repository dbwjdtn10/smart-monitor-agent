from datetime import datetime, timezone

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing
from src.notifiers.base import BaseNotifier


class ConcreteNotifier(BaseNotifier):
    async def send_deal_alert(self, listing, score, message=None):
        return True

    async def send_text(self, text):
        return True


class TestBaseNotifier:
    def setup_method(self):
        self.notifier = ConcreteNotifier()

    def test_format_deal_message(self):
        listing = RawListing(
            id="danggeun_123",
            platform="danggeun",
            title="닌텐도 스위치 OLED 미개봉",
            price=180000,
            description="급처분합니다",
            url="https://www.daangn.com/articles/123",
            location="서울 강남구",
            posted_at=datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc),
        )
        score = DealScore(
            score=92,
            market_price_estimate=280000,
            discount_rate=0.35,
            risk_level="low",
            reasoning="미개봉 제품이 시세 대비 35% 저렴한 급매물",
            tags=["급매", "미개봉", "택포"],
        )

        message = self.notifier.format_deal_message(listing, score)

        assert "92/100" in message
        assert "닌텐도 스위치 OLED 미개봉" in message
        assert "180,000원" in message
        assert "280,000원" in message
        assert "-35%" in message
        assert "서울 강남구" in message
        assert "#급매" in message
        assert "🟢" in message
        assert "바로가기" in message

    def test_format_deal_message_minimal(self):
        listing = RawListing(
            id="test_1",
            platform="bunjang",
            title="테스트 매물",
            price=50000,
            description="",
            url="https://example.com",
        )
        score = DealScore(score=75, risk_level="medium")

        message = self.notifier.format_deal_message(listing, score)

        assert "75/100" in message
        assert "🟡" in message
