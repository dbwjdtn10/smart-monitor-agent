"""Telegram 명령어 핸들러 단위 테스트"""

import pytest

from src.storage.repository import Repository
from src.telegram_commands import TelegramCommandHandler


@pytest.fixture
async def repo(tmp_path):
    db_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    repository = Repository(database_url=db_url)
    await repository.init_db()
    yield repository
    await repository.close()


@pytest.mark.asyncio
async def test_handler_creates_with_repo(repo):
    handler = TelegramCommandHandler(repo)
    assert handler.repo is repo


@pytest.mark.asyncio
async def test_filter_workflow_via_repo(repo):
    """필터 설정 → 조회 → 비활성화 → 삭제 전체 흐름"""
    # 필터 생성
    uf = await repo.save_user_filter(
        chat_id="12345",
        keywords=["맥북", "아이폰"],
        max_price=500000,
        min_discount_rate=0.15,
        locations=["서울"],
    )
    assert uf.keywords == ["맥북", "아이폰"]

    # 조회
    fetched = await repo.get_user_filter("12345")
    assert fetched is not None
    assert fetched.max_price == 500000

    # 비활성화
    await repo.toggle_user_filter("12345", active=False)
    fetched = await repo.get_user_filter("12345")
    assert fetched.is_active is False

    # 활성 필터 목록에서 제외
    active = await repo.get_active_filters()
    assert len(active) == 0

    # 삭제
    await repo.delete_user_filter("12345")
    assert await repo.get_user_filter("12345") is None
