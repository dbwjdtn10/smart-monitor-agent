from datetime import datetime, timezone

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from src.analyzers.deal_scorer import DealScore
from src.config import settings
from src.crawlers.base import RawListing
from src.storage.models import Base, Listing, NotificationLog, UserFilter

logger = structlog.get_logger()


class Repository:
    """비동기 CRUD 레포지토리"""

    def __init__(self, database_url: str | None = None):
        self.engine = create_async_engine(
            database_url or settings.database_url,
            echo=False,
        )
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    async def init_db(self) -> None:
        """DB 테이블 생성"""
        async with self.engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("repository.db_initialized")

    async def get_existing_platform_ids(self) -> set[str]:
        """이미 저장된 매물 플랫폼 ID 목록 조회"""
        async with self.session_factory() as session:
            result = await session.execute(select(Listing.platform_id))
            return {row[0] for row in result.all()}

    async def save_listing(
        self, listing: RawListing, score: DealScore | None = None
    ) -> Listing:
        """매물 저장 (분석 결과 포함)"""
        async with self.session_factory() as session:
            db_listing = Listing(
                platform=listing.platform,
                platform_id=listing.id,
                title=listing.title,
                price=listing.price,
                description=listing.description,
                url=listing.url,
                location=listing.location,
                posted_at=listing.posted_at,
                crawled_at=datetime.now(timezone.utc),
            )

            if score:
                db_listing.deal_score = score.score
                db_listing.market_price_estimate = score.market_price_estimate
                db_listing.discount_rate = score.discount_rate
                db_listing.risk_level = score.risk_level
                db_listing.tags = score.tags

            session.add(db_listing)
            await session.commit()
            await session.refresh(db_listing)

            logger.info(
                "repository.listing_saved",
                platform_id=listing.id,
                title=listing.title[:30],
                score=score.score if score else None,
            )
            return db_listing

    async def mark_notified(self, listing_id: int, channel: str = "telegram") -> None:
        """매물 알림 완료 표시"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Listing).where(Listing.id == listing_id)
            )
            db_listing = result.scalar_one_or_none()
            if db_listing:
                db_listing.notified = True
                notification = NotificationLog(
                    listing_id=listing_id,
                    sent_at=datetime.now(timezone.utc),
                    channel=channel,
                )
                session.add(notification)
                await session.commit()

    async def get_unnotified_deals(self, min_score: int = 70) -> list[Listing]:
        """알림 미발송 + 스코어 조건 충족 매물 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Listing)
                .where(Listing.notified == False)  # noqa: E712
                .where(Listing.deal_score >= min_score)
                .order_by(Listing.deal_score.desc())
            )
            return list(result.scalars().all())

    # ── UserFilter CRUD ──

    async def save_user_filter(
        self,
        chat_id: str,
        keywords: list[str],
        max_price: int | None = None,
        min_discount_rate: float | None = None,
        locations: list[str] | None = None,
        notify_frequency: str = "instant",
    ) -> UserFilter:
        """유저 필터 생성/업데이트"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(UserFilter).where(UserFilter.telegram_chat_id == chat_id)
            )
            existing = result.scalar_one_or_none()

            if existing:
                existing.keywords = keywords
                existing.max_price = max_price
                existing.min_discount_rate = min_discount_rate
                existing.locations = locations or []
                existing.notify_frequency = notify_frequency
                existing.is_active = True
                await session.commit()
                await session.refresh(existing)
                return existing

            user_filter = UserFilter(
                telegram_chat_id=chat_id,
                keywords=keywords,
                max_price=max_price,
                min_discount_rate=min_discount_rate,
                locations=locations or [],
                notify_frequency=notify_frequency,
                is_active=True,
            )
            session.add(user_filter)
            await session.commit()
            await session.refresh(user_filter)
            logger.info("repository.filter_saved", chat_id=chat_id)
            return user_filter

    async def get_user_filter(self, chat_id: str) -> UserFilter | None:
        """유저 필터 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(UserFilter).where(UserFilter.telegram_chat_id == chat_id)
            )
            return result.scalar_one_or_none()

    async def get_active_filters(self) -> list[UserFilter]:
        """활성화된 모든 유저 필터 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(UserFilter).where(UserFilter.is_active == True)  # noqa: E712
            )
            return list(result.scalars().all())

    async def delete_user_filter(self, chat_id: str) -> bool:
        """유저 필터 삭제"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(UserFilter).where(UserFilter.telegram_chat_id == chat_id)
            )
            user_filter = result.scalar_one_or_none()
            if user_filter:
                await session.delete(user_filter)
                await session.commit()
                return True
            return False

    async def toggle_user_filter(self, chat_id: str, active: bool) -> bool:
        """유저 필터 활성/비활성 토글"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(UserFilter).where(UserFilter.telegram_chat_id == chat_id)
            )
            user_filter = result.scalar_one_or_none()
            if user_filter:
                user_filter.is_active = active
                await session.commit()
                return True
            return False

    def matches_filter(self, listing: Listing, user_filter: UserFilter) -> bool:
        """매물이 유저 필터 조건에 맞는지 확인"""
        keywords: list[str] = user_filter.keywords or []
        if keywords:
            title_lower = listing.title.lower()
            if not any(kw.lower() in title_lower for kw in keywords):
                return False

        if user_filter.max_price and listing.price > user_filter.max_price:
            return False

        if user_filter.min_discount_rate and listing.discount_rate:
            if listing.discount_rate < user_filter.min_discount_rate:
                return False

        locations: list[str] = user_filter.locations or []
        if locations and listing.location:
            if not any(loc in listing.location for loc in locations):
                return False

        return True

    # ── 통계/이력 조회 ──

    async def get_recent_listings(self, limit: int = 50) -> list[Listing]:
        """최근 매물 목록 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Listing).order_by(Listing.crawled_at.desc()).limit(limit)
            )
            return list(result.scalars().all())

    async def get_top_deals(self, limit: int = 20) -> list[Listing]:
        """최고 딜 매물 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(Listing)
                .where(Listing.deal_score.isnot(None))
                .order_by(Listing.deal_score.desc())
                .limit(limit)
            )
            return list(result.scalars().all())

    async def get_notification_history(self, limit: int = 50) -> list[NotificationLog]:
        """알림 이력 조회"""
        async with self.session_factory() as session:
            result = await session.execute(
                select(NotificationLog).order_by(NotificationLog.sent_at.desc()).limit(limit)
            )
            return list(result.scalars().all())

    async def get_listing_stats(self) -> dict:
        """전체 통계"""
        async with self.session_factory() as session:
            from sqlalchemy import func

            total = (await session.execute(select(func.count(Listing.id)))).scalar() or 0
            scored = (
                await session.execute(
                    select(func.count(Listing.id)).where(Listing.deal_score.isnot(None))
                )
            ).scalar() or 0
            notified = (
                await session.execute(
                    select(func.count(Listing.id)).where(Listing.notified == True)  # noqa: E712
                )
            ).scalar() or 0
            avg_score = (
                await session.execute(
                    select(func.avg(Listing.deal_score)).where(Listing.deal_score.isnot(None))
                )
            ).scalar()

            return {
                "total_listings": total,
                "scored_listings": scored,
                "notified_listings": notified,
                "avg_deal_score": round(avg_score, 1) if avg_score else 0,
            }

    async def close(self) -> None:
        """엔진 종료"""
        await self.engine.dispose()
