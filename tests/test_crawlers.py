from datetime import datetime, timezone

import pytest

from src.crawlers.base import BaseCrawler, RawListing


class TestRawListing:
    def test_create_listing(self):
        listing = RawListing(
            id="danggeun_123",
            platform="danggeun",
            title="맥북 프로 M3 급처분",
            price=1500000,
            description="이사 정리로 급처합니다",
            url="https://www.daangn.com/articles/123",
            images=["https://example.com/img.jpg"],
            location="서울 강남구",
            posted_at=datetime.now(timezone.utc),
            seller_info={"trades": 15, "rating": 4.5},
        )
        assert listing.id == "danggeun_123"
        assert listing.platform == "danggeun"
        assert listing.price == 1500000
        assert len(listing.images) == 1

    def test_default_values(self):
        listing = RawListing(
            id="test_1",
            platform="test",
            title="테스트",
            price=10000,
            description="",
            url="https://example.com",
        )
        assert listing.images == []
        assert listing.location == ""
        assert listing.posted_at is None
        assert listing.seller_info == {}


class TestBaseCrawler:
    def test_parse_price_normal(self):
        assert BaseCrawler.parse_price("150,000원") == 150000

    def test_parse_price_with_text(self):
        assert BaseCrawler.parse_price("가격: 1,500,000원") == 1500000

    def test_parse_price_empty(self):
        assert BaseCrawler.parse_price("가격미정") == 0

    def test_parse_price_plain_number(self):
        assert BaseCrawler.parse_price("50000") == 50000

    def test_parse_price_no_digits(self):
        assert BaseCrawler.parse_price("무료나눔") == 0
