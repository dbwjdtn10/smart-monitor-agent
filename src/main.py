import asyncio
import signal
import sys

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from telegram import Bot
from telegram.ext import Application

from src.analyzers.deal_scorer import DealScorer
from src.analyzers.dedup import DedupFilter
from src.analyzers.signal_detector import SignalDetector
from src.config import settings
from src.exceptions import ConfigurationError
from src.health import HealthCheck, PipelineTimer
from src.logging_config import setup_from_env
from src.notifiers.telegram import TelegramNotifier
from src.storage.repository import Repository
from src.telegram_commands import TelegramCommandHandler
from src.usecases import get_usecase

setup_from_env()

logger = structlog.get_logger()


class MonitoringBot:
    """메인 모니터링 봇 파이프라인 — 유즈케이스 플러그인 기반"""

    def __init__(self, mode: str | None = None):
        self.usecase = get_usecase(mode or settings.bot_mode)
        self.repo = Repository()
        self.dedup = DedupFilter()
        self.scorer = DealScorer(mode=self.usecase.mode)
        self.signal_detector = SignalDetector(
            patterns=self.usecase.get_signal_patterns()
        )
        self.notifier = TelegramNotifier()
        self.crawlers = self.usecase.get_crawlers()
        self.health = HealthCheck(bot_mode=self.usecase.mode)

        logger.info("bot.mode", mode=self.usecase.mode, name=self.usecase.name)

    async def init(self) -> None:
        await self.repo.init_db()
        existing_ids = await self.repo.get_existing_platform_ids()
        self.dedup.load_seen_ids(existing_ids)
        logger.info("bot.initialized", existing_listings=len(existing_ids))

    async def run_pipeline(self) -> None:
        logger.info("pipeline.start", mode=self.usecase.mode)
        timer = PipelineTimer()
        crawled_count = 0
        notified_count = 0

        try:
            with timer:
                # 1. 크롤링
                all_listings = []
                tasks = []
                for crawler in self.crawlers:
                    for keyword in settings.keywords_list:
                        for region in settings.regions_list:
                            tasks.append(crawler.fetch_listings(keyword, region))

                results = await asyncio.gather(*tasks, return_exceptions=True)
                for result in results:
                    if isinstance(result, Exception):
                        logger.error(
                            "pipeline.crawl_error",
                            error=str(result),
                            error_type=type(result).__name__,
                        )
                    else:
                        all_listings.extend(result)

                crawled_count = len(all_listings)
                logger.info("pipeline.crawled", total=crawled_count)

                if not all_listings:
                    logger.info("pipeline.no_listings")
                    self.health.metrics.record_success(timer.duration, 0, 0)
                    return

                # 2. 중복 필터링
                new_listings = self.dedup.filter_new(all_listings)
                if not new_listings:
                    logger.info("pipeline.all_duplicates")
                    self.health.metrics.record_success(timer.duration, crawled_count, 0)
                    return

                # 3. 시그널 탐지
                candidates = []
                for listing in new_listings:
                    signals = self.signal_detector.detect_signals(listing)
                    if signals["signal_score"] >= self.usecase.min_signal_score:
                        candidates.append((listing, signals))

                logger.info("pipeline.candidates", count=len(candidates))

                if not candidates:
                    for listing in new_listings:
                        await self.repo.save_listing(listing)
                    self.health.metrics.record_success(
                        timer.duration, crawled_count, 0
                    )
                    return

                # 4. AI 분석
                candidate_listings = [c[0] for c in candidates]
                scores = await self.scorer.score_batch(candidate_listings)

                # 5. 저장 + 알림
                for (listing, signals), score in zip(candidates, scores, strict=True):
                    score.tags = list(set(score.tags + signals.get("tags", [])))
                    db_listing = await self.repo.save_listing(listing, score)

                    if (
                        score.score >= settings.min_deal_score
                        and score.discount_rate >= settings.min_discount_rate
                    ):
                        message = self.usecase.format_alert(listing, score)
                        success = await self._notify_admin(
                            listing, score, db_listing.id, message
                        )
                        if success:
                            notified_count += 1
                        await self._notify_matched_users(
                            listing, score, db_listing, message
                        )

                # 시그널 미달 매물도 저장
                signaled_ids = {c[0].id for c in candidates}
                for listing in new_listings:
                    if listing.id not in signaled_ids:
                        await self.repo.save_listing(listing)

            self.health.metrics.record_success(
                timer.duration, crawled_count, notified_count
            )
            logger.info(
                "pipeline.done",
                duration=f"{timer.duration:.1f}s",
                crawled=crawled_count,
                notified=notified_count,
            )

        except Exception as e:
            self.health.metrics.record_failure(timer.duration, str(e))
            logger.error(
                "pipeline.failed",
                error=str(e),
                error_type=type(e).__name__,
                consecutive_failures=self.health.metrics.consecutive_failures,
            )

    async def _notify_admin(
        self, listing, score, listing_id: int, message: str
    ) -> bool:
        success = await self.notifier.send_deal_alert(listing, score, message=message)
        if success:
            await self.repo.mark_notified(listing_id, channel="telegram")
            logger.info(
                "pipeline.admin_notified",
                title=listing.title[:30],
                score=score.score,
            )
        return success

    async def _notify_matched_users(
        self, listing, score, db_listing, message: str
    ) -> None:
        active_filters = await self.repo.get_active_filters()
        bot = Bot(token=settings.telegram_bot_token)

        for user_filter in active_filters:
            if user_filter.telegram_chat_id == settings.telegram_admin_chat_id:
                continue

            if self.repo.matches_filter(db_listing, user_filter):
                try:
                    await bot.send_message(
                        chat_id=user_filter.telegram_chat_id,
                        text=message,
                    )
                    logger.info(
                        "pipeline.user_notified",
                        chat_id=user_filter.telegram_chat_id,
                        title=listing.title[:30],
                    )
                except Exception as e:
                    logger.error(
                        "pipeline.user_notify_error",
                        chat_id=user_filter.telegram_chat_id,
                        error=str(e),
                    )

    async def shutdown(self) -> None:
        await self.repo.close()
        logger.info("bot.shutdown")


async def main() -> None:
    # Startup validation
    try:
        settings.validate_or_raise()
    except ConfigurationError as e:
        logger.error("startup.config_error", error=str(e))
        sys.exit(1)

    bot = MonitoringBot()
    await bot.init()

    # Telegram 봇 앱
    telegram_app = Application.builder().token(settings.telegram_bot_token).build()
    cmd_handler = TelegramCommandHandler(bot.repo, health=bot.health)
    cmd_handler.register(telegram_app)

    mode_name = bot.usecase.name
    await bot.notifier.send_text(f"🤖 모니터링 봇 시작! [{mode_name}]")

    # 스케줄러
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        bot.run_pipeline,
        trigger=IntervalTrigger(minutes=settings.crawl_interval_minutes),
        id="monitoring_pipeline",
        name=f"{mode_name} 파이프라인",
        max_instances=1,
    )
    scheduler.start()

    logger.info(
        "bot.started",
        mode=bot.usecase.mode,
        interval_minutes=settings.crawl_interval_minutes,
        keywords=settings.keywords_list,
        regions=settings.regions_list,
    )

    await bot.run_pipeline()

    # Telegram 폴링 시작
    await telegram_app.initialize()
    await telegram_app.start()
    await telegram_app.updater.start_polling()
    logger.info("telegram.polling_started")

    # 종료 대기
    stop_event = asyncio.Event()

    def handle_signal(*_):
        stop_event.set()

    if sys.platform != "win32":
        loop = asyncio.get_event_loop()
        loop.add_signal_handler(signal.SIGINT, handle_signal)
        loop.add_signal_handler(signal.SIGTERM, handle_signal)
    else:
        signal.signal(signal.SIGINT, handle_signal)
        signal.signal(signal.SIGTERM, handle_signal)

    try:
        await stop_event.wait()
    finally:
        logger.info("bot.shutting_down")
        await telegram_app.updater.stop()
        await telegram_app.stop()
        await telegram_app.shutdown()
        scheduler.shutdown()
        await bot.notifier.send_text(
            f"🛑 모니터링 봇 종료\n{bot.health.format_status_message()}"
        )
        await bot.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
