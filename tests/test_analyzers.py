from datetime import datetime, timedelta, timezone

import pytest

from src.analyzers.dedup import DedupFilter
from src.analyzers.signal_detector import SignalDetector
from src.crawlers.base import RawListing


def make_listing(**kwargs) -> RawListing:
    defaults = {
        "id": "test_1",
        "platform": "danggeun",
        "title": "테스트 매물",
        "price": 100000,
        "description": "",
        "url": "https://example.com",
    }
    defaults.update(kwargs)
    return RawListing(**defaults)


# ── SignalDetector: 기본(중고거래) 패턴 ──

class TestSignalDetectorDefault:
    def setup_method(self):
        self.detector = SignalDetector()

    def test_urgent_signals(self):
        listing = make_listing(
            title="맥북 프로 급처분합니다",
            description="이사 정리로 급히 팝니다 네고 가능",
        )
        result = self.detector.detect_signals(listing)
        assert result["signal_score"] > 0
        assert len(result["urgent_signals"]) >= 2

    def test_positive_signals(self):
        listing = make_listing(
            title="아이폰 15 미개봉 풀박스 택포",
            description="새 제품입니다",
        )
        result = self.detector.detect_signals(listing)
        assert len(result["condition_signals"]) >= 2

    def test_fresh_listing(self):
        listing = make_listing(
            title="PS5 팝니다",
            posted_at=datetime.now(timezone.utc) - timedelta(minutes=10),
        )
        result = self.detector.detect_signals(listing)
        assert result["is_fresh"] is True
        assert result["signal_score"] >= 25

    def test_old_listing(self):
        listing = make_listing(
            title="PS5 팝니다",
            posted_at=datetime.now(timezone.utc) - timedelta(hours=2),
        )
        result = self.detector.detect_signals(listing)
        assert result["is_fresh"] is False

    def test_no_signals(self):
        listing = make_listing(title="중고 책 팝니다", description="상태 좋습니다")
        result = self.detector.detect_signals(listing)
        assert result["signal_score"] == 0

    def test_combined_signals(self):
        listing = make_listing(
            title="닌텐도 스위치 OLED 미개봉 급처분",
            description="출국 때문에 급히 팝니다 택포",
            posted_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        )
        result = self.detector.detect_signals(listing)
        assert result["signal_score"] >= 50
        assert "급매" in result["tags"]
        assert "신규등록" in result["tags"]


# ── SignalDetector: 커스텀 패턴 (유즈케이스 주입) ──

class TestSignalDetectorCustom:
    def setup_method(self):
        self.detector = SignalDetector(patterns={
            "urgent": [r"급구", r"ASAP", r"즉시\s*입사"],
            "positive": [r"스톡옵션", r"리모트", r"재택"],
        })

    def test_job_urgent_signals(self):
        listing = make_listing(title="백엔드 개발자 급구 즉시 입사")
        result = self.detector.detect_signals(listing)
        assert len(result["urgent_signals"]) >= 2

    def test_job_positive_signals(self):
        listing = make_listing(title="프론트엔드 개발자 (리모트, 스톡옵션)")
        result = self.detector.detect_signals(listing)
        assert len(result["condition_signals"]) >= 2

    def test_job_no_match_default_patterns(self):
        listing = make_listing(title="미개봉 맥북 급처분")
        result = self.detector.detect_signals(listing)
        # "급처분"은 커스텀 패턴에 없으므로 urgent 안 잡힘
        assert len(result["urgent_signals"]) == 0


# ── DedupFilter ──

class TestDedupFilter:
    def setup_method(self):
        self.dedup = DedupFilter()

    def test_new_listing(self):
        listing = make_listing(id="test_1")
        assert self.dedup.is_duplicate(listing) is False

    def test_duplicate_by_id(self):
        listing = make_listing(id="test_1")
        self.dedup.mark_seen(listing)
        assert self.dedup.is_duplicate(listing) is True

    def test_duplicate_by_content(self):
        listing1 = make_listing(id="danggeun_1", title="맥북 프로", price=1500000)
        listing2 = make_listing(id="bunjang_1", title="맥북 프로", price=1500000)
        self.dedup.mark_seen(listing1)
        assert self.dedup.is_duplicate(listing2) is True

    def test_different_price_not_duplicate(self):
        listing1 = make_listing(id="test_1", title="맥북 프로", price=1500000)
        listing2 = make_listing(id="test_2", title="맥북 프로", price=1600000)
        self.dedup.mark_seen(listing1)
        assert self.dedup.is_duplicate(listing2) is False

    def test_filter_new(self):
        listings = [
            make_listing(id="test_1", title="매물1", price=100000),
            make_listing(id="test_2", title="매물2", price=200000),
            make_listing(id="test_1", title="매물1", price=100000),
        ]
        new = self.dedup.filter_new(listings)
        assert len(new) == 2

    def test_load_seen_ids(self):
        self.dedup.load_seen_ids({"existing_1", "existing_2"})
        listing = make_listing(id="existing_1")
        assert self.dedup.is_duplicate(listing) is True
