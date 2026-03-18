"""파이프라인 통합 테스트 — 크롤러/분석기/저장소를 모킹하여 전체 흐름 검증"""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing
from src.health import ComponentStatus
from src.main import MonitoringBot


def make_listing(id_: str = "test_1", **kwargs) -> RawListing:
    defaults = {
        "id": id_,
        "platform": "danggeun",
        "title": "맥북 프로 M3 급처분 미개봉",
        "price": 1500000,
        "description": "이사 정리 네고 가능",
        "url": "https://example.com/item/1",
        "location": "서울 강남구",
        "posted_at": datetime.now(UTC),
    }
    defaults.update(kwargs)
    return RawListing(**defaults)


def make_score(**kwargs) -> DealScore:
    defaults = {
        "score": 85,
        "market_price_estimate": 2000000,
        "discount_rate": 0.25,
        "risk_level": "low",
        "reasoning": "시세 대비 25% 할인",
        "tags": ["급매", "미개봉"],
    }
    defaults.update(kwargs)
    return DealScore(**defaults)


@pytest.fixture
async def bot(tmp_path):
    """모킹된 의존성으로 MonitoringBot 생성"""
    with patch("src.main.settings") as mock_settings:
        mock_settings.bot_mode = "used_goods"
        mock_settings.keywords_list = ["맥북"]
        mock_settings.regions_list = ["서울"]
        mock_settings.min_deal_score = 70
        mock_settings.min_discount_rate = 0.15
        mock_settings.telegram_bot_token = "test-token"
        mock_settings.telegram_admin_chat_id = "12345"
        mock_settings.crawl_interval_minutes = 5
        mock_settings.database_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
        mock_settings.gemini_api_key = "test-key"
        mock_settings.ai_model = "gemini-2.0-flash"
        mock_settings.crawler_timeout_ms = 30000
        mock_settings.crawler_request_delay = 3.0
        mock_settings.max_listings_per_crawl = 20
        mock_settings.prompts_dir = "prompts"

        bot = MonitoringBot.__new__(MonitoringBot)
        bot.usecase = MagicMock()
        bot.usecase.mode = "used_goods"
        bot.usecase.name = "중고거래 급매물 모니터링"
        bot.usecase.min_signal_score = 20
        bot.usecase.format_alert = MagicMock(return_value="테스트 알림 메시지")

        from src.analyzers.dedup import DedupFilter
        from src.analyzers.signal_detector import SignalDetector
        from src.health import HealthCheck
        from src.storage.repository import Repository

        bot.repo = Repository(
            database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
        )
        await bot.repo.init_db()
        bot.dedup = DedupFilter()
        bot.signal_detector = SignalDetector()
        bot.scorer = MagicMock()
        bot.notifier = MagicMock()
        bot.crawlers = [MagicMock()]
        bot.health = HealthCheck(bot_mode="used_goods")

        yield bot
        await bot.repo.close()


class TestPipelineFlow:
    @pytest.mark.asyncio
    async def test_empty_crawl_results(self, bot):
        """크롤링 결과가 비어있으면 조기 종료"""
        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[])

        await bot.run_pipeline()

        assert bot.health.metrics.total_runs == 1
        assert bot.health.metrics.successful_runs == 1
        bot.scorer.score_batch.assert_not_called()

    @pytest.mark.asyncio
    async def test_all_duplicates_skipped(self, bot):
        """모두 중복이면 AI 분석 건너뛰기"""
        listing = make_listing()
        bot.dedup.mark_seen(listing)  # 미리 seen 처리
        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[listing])

        await bot.run_pipeline()

        assert bot.health.metrics.successful_runs == 1
        bot.scorer.score_batch.assert_not_called()

    @pytest.mark.asyncio
    async def test_full_pipeline_with_notification(self, bot):
        """전체 파이프라인: 크롤링 → 시그널 → AI → 저장 → 알림"""
        listing = make_listing(
            title="맥북 프로 급처분 미개봉 풀박스",
            description="이사 정리 급히 팝니다 네고 가능 택포",
        )
        score = make_score()

        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[listing])
        bot.scorer.score_batch = AsyncMock(return_value=[score])
        bot.scorer.score_safe = AsyncMock(return_value=score)
        bot.notifier.send_deal_alert = AsyncMock(return_value=True)
        bot.repo.get_active_filters = AsyncMock(return_value=[])

        await bot.run_pipeline()

        assert bot.health.metrics.successful_runs == 1
        assert bot.health.metrics.total_listings_crawled == 1
        bot.usecase.format_alert.assert_called_once()
        bot.notifier.send_deal_alert.assert_called_once()

    @pytest.mark.asyncio
    async def test_low_score_not_notified(self, bot):
        """낮은 스코어는 알림 안 보냄"""
        listing = make_listing(
            title="맥북 프로 급처분",
            description="이사 정리",
        )
        low_score = make_score(score=30, discount_rate=0.05)

        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[listing])
        bot.scorer.score_batch = AsyncMock(return_value=[low_score])
        bot.scorer.score_safe = AsyncMock(return_value=low_score)
        bot.notifier.send_deal_alert = AsyncMock(return_value=True)
        bot.repo.get_active_filters = AsyncMock(return_value=[])

        await bot.run_pipeline()

        bot.notifier.send_deal_alert.assert_not_called()

    @pytest.mark.asyncio
    async def test_crawler_error_recorded(self, bot):
        """크롤러 에러 시에도 파이프라인은 계속 진행"""
        bot.crawlers[0].fetch_listings = AsyncMock(
            side_effect=Exception("네트워크 오류")
        )

        await bot.run_pipeline()

        # 에러가 발생해도 파이프라인 자체는 성공 (no_listings)
        assert bot.health.metrics.total_runs == 1

    @pytest.mark.asyncio
    async def test_health_tracks_metrics(self, bot):
        """헬스체크가 파이프라인 메트릭을 정확히 추적"""
        listing = make_listing()
        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[listing])
        bot.scorer.score_batch = AsyncMock(return_value=[make_score()])
        bot.scorer.score_safe = AsyncMock(return_value=make_score())
        bot.notifier.send_deal_alert = AsyncMock(return_value=True)
        bot.repo.get_active_filters = AsyncMock(return_value=[])

        # 2번 실행
        await bot.run_pipeline()
        bot.dedup = __import__("src.analyzers.dedup", fromlist=["DedupFilter"]).DedupFilter()
        listing2 = make_listing(id_="test_2", title="아이폰 15 급처분 미개봉")
        bot.crawlers[0].fetch_listings = AsyncMock(return_value=[listing2])

        await bot.run_pipeline()

        assert bot.health.metrics.total_runs == 2
        assert bot.health.metrics.total_listings_crawled >= 2
        assert bot.health.status == ComponentStatus.HEALTHY


class TestPipelineResilience:
    @pytest.mark.asyncio
    async def test_partial_crawler_failure(self, bot):
        """일부 크롤러만 실패해도 나머지 결과는 처리"""
        good_crawler = MagicMock()
        good_crawler.fetch_listings = AsyncMock(
            return_value=[make_listing(id_="good_1")]
        )
        bad_crawler = MagicMock()
        bad_crawler.fetch_listings = AsyncMock(
            side_effect=Exception("크롤러 다운")
        )
        bot.crawlers = [good_crawler, bad_crawler]
        bot.scorer.score_batch = AsyncMock(return_value=[make_score()])
        bot.scorer.score_safe = AsyncMock(return_value=make_score())
        bot.notifier.send_deal_alert = AsyncMock(return_value=True)
        bot.repo.get_active_filters = AsyncMock(return_value=[])

        await bot.run_pipeline()

        assert bot.health.metrics.successful_runs == 1
        assert bot.health.metrics.total_listings_crawled >= 1
