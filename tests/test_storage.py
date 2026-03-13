from datetime import datetime, timezone

import pytest

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing
from src.storage.models import Listing, UserFilter
from src.storage.repository import Repository


@pytest.fixture
async def repo(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    repository = Repository(database_url=db_url)
    await repository.init_db()
    yield repository
    await repository.close()


def make_listing(**kwargs) -> RawListing:
    defaults = {
        "id": "test_1",
        "platform": "danggeun",
        "title": "테스트 매물",
        "price": 100000,
        "description": "테스트 설명",
        "url": "https://example.com",
        "location": "서울",
        "posted_at": datetime.now(timezone.utc),
    }
    defaults.update(kwargs)
    return RawListing(**defaults)


# ── Listing CRUD ──

@pytest.mark.asyncio
async def test_save_listing(repo):
    listing = make_listing()
    db_listing = await repo.save_listing(listing)
    assert db_listing.id is not None
    assert db_listing.platform_id == "test_1"
    assert db_listing.title == "테스트 매물"


@pytest.mark.asyncio
async def test_save_listing_with_score(repo):
    listing = make_listing()
    score = DealScore(
        score=85,
        market_price_estimate=150000,
        discount_rate=0.33,
        risk_level="low",
        tags=["급매", "미개봉"],
    )
    db_listing = await repo.save_listing(listing, score)
    assert db_listing.deal_score == 85
    assert db_listing.discount_rate == 0.33


@pytest.mark.asyncio
async def test_get_existing_platform_ids(repo):
    await repo.save_listing(make_listing(id="danggeun_1"))
    await repo.save_listing(make_listing(id="bunjang_2"))

    ids = await repo.get_existing_platform_ids()
    assert "danggeun_1" in ids
    assert "bunjang_2" in ids


@pytest.mark.asyncio
async def test_get_unnotified_deals(repo):
    listing = make_listing()
    score = DealScore(score=90, market_price_estimate=200000, discount_rate=0.5, risk_level="low")
    await repo.save_listing(listing, score)

    deals = await repo.get_unnotified_deals(min_score=70)
    assert len(deals) == 1
    assert deals[0].deal_score == 90


@pytest.mark.asyncio
async def test_mark_notified(repo):
    listing = make_listing()
    score = DealScore(score=90, market_price_estimate=200000, discount_rate=0.5, risk_level="low")
    db_listing = await repo.save_listing(listing, score)

    await repo.mark_notified(db_listing.id)

    deals = await repo.get_unnotified_deals(min_score=70)
    assert len(deals) == 0


# ── UserFilter CRUD ──

@pytest.mark.asyncio
async def test_save_user_filter(repo):
    uf = await repo.save_user_filter(
        chat_id="12345",
        keywords=["맥북", "아이폰"],
        max_price=1000000,
        min_discount_rate=0.2,
        locations=["서울", "경기"],
    )
    assert uf.telegram_chat_id == "12345"
    assert uf.keywords == ["맥북", "아이폰"]
    assert uf.max_price == 1000000
    assert uf.is_active is True


@pytest.mark.asyncio
async def test_update_user_filter(repo):
    await repo.save_user_filter(chat_id="12345", keywords=["맥북"])
    updated = await repo.save_user_filter(chat_id="12345", keywords=["맥북", "PS5"])
    assert updated.keywords == ["맥북", "PS5"]


@pytest.mark.asyncio
async def test_get_user_filter(repo):
    await repo.save_user_filter(chat_id="12345", keywords=["맥북"])
    uf = await repo.get_user_filter("12345")
    assert uf is not None
    assert uf.keywords == ["맥북"]

    none_filter = await repo.get_user_filter("99999")
    assert none_filter is None


@pytest.mark.asyncio
async def test_get_active_filters(repo):
    await repo.save_user_filter(chat_id="111", keywords=["맥북"])
    await repo.save_user_filter(chat_id="222", keywords=["아이폰"])
    await repo.toggle_user_filter("222", active=False)

    active = await repo.get_active_filters()
    assert len(active) == 1
    assert active[0].telegram_chat_id == "111"


@pytest.mark.asyncio
async def test_toggle_user_filter(repo):
    await repo.save_user_filter(chat_id="12345", keywords=["맥북"])

    result = await repo.toggle_user_filter("12345", active=False)
    assert result is True

    uf = await repo.get_user_filter("12345")
    assert uf.is_active is False

    # 없는 chat_id
    result = await repo.toggle_user_filter("99999", active=True)
    assert result is False


@pytest.mark.asyncio
async def test_delete_user_filter(repo):
    await repo.save_user_filter(chat_id="12345", keywords=["맥북"])
    assert await repo.delete_user_filter("12345") is True
    assert await repo.get_user_filter("12345") is None
    assert await repo.delete_user_filter("12345") is False


# ── Filter Matching ──

@pytest.mark.asyncio
async def test_matches_filter_keywords(repo):
    uf = await repo.save_user_filter(chat_id="111", keywords=["맥북", "아이폰"])

    listing_match = Listing(
        platform="danggeun", platform_id="t1", title="맥북 프로 M3 급매",
        price=1500000, url="", location="서울",
    )
    listing_no = Listing(
        platform="danggeun", platform_id="t2", title="닌텐도 스위치",
        price=300000, url="", location="서울",
    )

    assert repo.matches_filter(listing_match, uf) is True
    assert repo.matches_filter(listing_no, uf) is False


@pytest.mark.asyncio
async def test_matches_filter_price(repo):
    uf = await repo.save_user_filter(chat_id="111", keywords=["맥북"], max_price=1000000)

    cheap = Listing(
        platform="danggeun", platform_id="t1", title="맥북 에어",
        price=800000, url="", location="",
    )
    expensive = Listing(
        platform="danggeun", platform_id="t2", title="맥북 프로",
        price=2000000, url="", location="",
    )

    assert repo.matches_filter(cheap, uf) is True
    assert repo.matches_filter(expensive, uf) is False


@pytest.mark.asyncio
async def test_matches_filter_location(repo):
    uf = await repo.save_user_filter(chat_id="111", keywords=["맥북"], locations=["서울", "경기"])

    seoul = Listing(
        platform="danggeun", platform_id="t1", title="맥북 프로",
        price=1000000, url="", location="서울 강남구",
    )
    busan = Listing(
        platform="danggeun", platform_id="t2", title="맥북 프로",
        price=1000000, url="", location="부산 해운대구",
    )

    assert repo.matches_filter(seoul, uf) is True
    assert repo.matches_filter(busan, uf) is False


# ── 통계/이력 ──

@pytest.mark.asyncio
async def test_get_listing_stats(repo):
    score = DealScore(score=80, market_price_estimate=200000, discount_rate=0.3, risk_level="low")
    await repo.save_listing(make_listing(id="t1"), score)
    await repo.save_listing(make_listing(id="t2"))

    stats = await repo.get_listing_stats()
    assert stats["total_listings"] == 2
    assert stats["scored_listings"] == 1
    assert stats["avg_deal_score"] == 80.0


@pytest.mark.asyncio
async def test_get_recent_and_top(repo):
    s1 = DealScore(score=90, market_price_estimate=200000, discount_rate=0.5, risk_level="low")
    s2 = DealScore(score=60, market_price_estimate=100000, discount_rate=0.1, risk_level="medium")
    await repo.save_listing(make_listing(id="t1", title="좋은딜"), s1)
    await repo.save_listing(make_listing(id="t2", title="보통딜"), s2)

    recent = await repo.get_recent_listings(limit=10)
    assert len(recent) == 2

    top = await repo.get_top_deals(limit=10)
    assert len(top) == 2
    assert top[0].deal_score == 90  # 스코어 내림차순
