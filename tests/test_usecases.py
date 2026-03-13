"""유즈케이스 플러그인 시스템 테스트"""

import pytest

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing
from src.usecases import USECASE_REGISTRY, get_usecase
from src.usecases.base import BaseUseCase


class TestUseCaseRegistry:
    def test_all_modes_registered(self):
        assert "used_goods" in USECASE_REGISTRY
        assert "job_posting" in USECASE_REGISTRY
        assert "price_tracker" in USECASE_REGISTRY

    def test_get_usecase_valid(self):
        uc = get_usecase("used_goods")
        assert isinstance(uc, BaseUseCase)
        assert uc.mode == "used_goods"

    def test_get_usecase_invalid(self):
        with pytest.raises(ValueError, match="지원하지 않는 모드"):
            get_usecase("nonexistent")


class TestUsedGoodsUseCase:
    def setup_method(self):
        self.uc = get_usecase("used_goods")

    def test_properties(self):
        assert self.uc.name == "중고거래 급매물 모니터링"
        assert self.uc.mode == "used_goods"
        assert len(self.uc.default_keywords) > 0

    def test_crawlers(self):
        crawlers = self.uc.get_crawlers()
        assert len(crawlers) == 3
        platforms = {c.platform for c in crawlers}
        assert "danggeun" in platforms
        assert "bunjang" in platforms
        assert "junggo" in platforms

    def test_signal_patterns(self):
        patterns = self.uc.get_signal_patterns()
        assert "urgent" in patterns
        assert "positive" in patterns
        assert len(patterns["urgent"]) > 0

    def test_format_alert(self):
        listing = RawListing(
            id="test_1", platform="danggeun",
            title="맥북 프로 급매", price=1500000,
            description="", url="https://example.com",
            location="서울",
        )
        score = DealScore(score=90, market_price_estimate=2000000,
                          discount_rate=0.25, risk_level="low",
                          tags=["급매"], reasoning="좋은 딜")
        msg = self.uc.format_alert(listing, score)
        assert "급매 발견" in msg
        assert "90/100" in msg
        assert "당근마켓" in msg


class TestJobPostingUseCase:
    def setup_method(self):
        self.uc = get_usecase("job_posting")

    def test_properties(self):
        assert self.uc.name == "채용공고 모니터링"
        assert self.uc.mode == "job_posting"

    def test_crawlers(self):
        crawlers = self.uc.get_crawlers()
        assert len(crawlers) == 2
        platforms = {c.platform for c in crawlers}
        assert "wanted" in platforms
        assert "saramin" in platforms

    def test_signal_patterns_different(self):
        patterns = self.uc.get_signal_patterns()
        # 채용공고 패턴에는 "급구"가 있어야 함
        urgent_joined = " ".join(patterns["urgent"])
        assert "급구" in urgent_joined

    def test_format_alert(self):
        listing = RawListing(
            id="test_1", platform="wanted",
            title="[토스] 백엔드 개발자", price=8000,
            description="", url="https://example.com",
            location="서울 강남",
        )
        score = DealScore(score=85, market_price_estimate=7000,
                          discount_rate=0.14, risk_level="low",
                          tags=["스톡옵션"], reasoning="좋은 처우")
        msg = self.uc.format_alert(listing, score)
        assert "채용공고 발견" in msg
        assert "원티드" in msg


class TestPriceTrackerUseCase:
    def setup_method(self):
        self.uc = get_usecase("price_tracker")

    def test_properties(self):
        assert self.uc.name == "해외직구 가격 추적"
        assert self.uc.mode == "price_tracker"

    def test_crawlers(self):
        crawlers = self.uc.get_crawlers()
        assert len(crawlers) == 2
        platforms = {c.platform for c in crawlers}
        assert "amazon" in platforms
        assert "aliexpress" in platforms

    def test_signal_patterns_english(self):
        patterns = self.uc.get_signal_patterns()
        urgent_joined = " ".join(patterns["urgent"])
        assert "flash" in urgent_joined or "deal" in urgent_joined

    def test_format_alert(self):
        listing = RawListing(
            id="test_1", platform="amazon",
            title="AirPods Pro 2nd Gen", price=24999,
            description="", url="https://example.com",
            location="US",
        )
        score = DealScore(score=88, market_price_estimate=350000,
                          discount_rate=0.30, risk_level="low",
                          tags=["할인"], reasoning="좋은 가격")
        msg = self.uc.format_alert(listing, score)
        assert "최저가 발견" in msg
        assert "Amazon" in msg
