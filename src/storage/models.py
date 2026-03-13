from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, ForeignKey
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Listing(Base):
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(20))
    platform_id: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(500))
    price: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(String(5000), default="")
    url: Mapped[str] = mapped_column(String(1000))
    location: Mapped[str] = mapped_column(String(200), default="")
    posted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    crawled_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    deal_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    market_price_estimate: Mapped[int | None] = mapped_column(Integer, nullable=True)
    discount_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    tags: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    notified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="active")


class UserFilter(Base):
    __tablename__ = "user_filters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_chat_id: Mapped[str] = mapped_column(String(50), index=True)
    keywords: Mapped[dict] = mapped_column(JSON, default=list)
    max_price: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_discount_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    locations: Mapped[dict] = mapped_column(JSON, default=list)
    notify_frequency: Mapped[str] = mapped_column(String(20), default="instant")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class NotificationLog(Base):
    __tablename__ = "notifications_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    listing_id: Mapped[int] = mapped_column(Integer, ForeignKey("listings.id"))
    user_filter_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("user_filters.id"), nullable=True
    )
    sent_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )
    channel: Mapped[str] = mapped_column(String(20))  # "telegram" | "discord"
