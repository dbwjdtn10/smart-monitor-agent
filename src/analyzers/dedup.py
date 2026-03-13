import hashlib

import structlog

from src.crawlers.base import RawListing

logger = structlog.get_logger()


class DedupFilter:
    """중복 매물 필터링"""

    def __init__(self):
        self._seen_ids: set[str] = set()
        self._seen_hashes: set[str] = set()

    def compute_hash(self, listing: RawListing) -> str:
        """매물의 고유 해시 생성 (제목 + 가격 기반)"""
        key = f"{listing.title.strip().lower()}|{listing.price}"
        return hashlib.md5(key.encode()).hexdigest()

    def is_duplicate(self, listing: RawListing) -> bool:
        """중복 여부 확인"""
        # 1. 플랫폼 고유 ID 기반 체크
        if listing.id in self._seen_ids:
            return True

        # 2. 콘텐츠 해시 기반 체크 (크로스 플랫폼 중복)
        content_hash = self.compute_hash(listing)
        if content_hash in self._seen_hashes:
            return True

        return False

    def mark_seen(self, listing: RawListing) -> None:
        """매물을 확인됨으로 표시"""
        self._seen_ids.add(listing.id)
        self._seen_hashes.add(self.compute_hash(listing))

    def filter_new(self, listings: list[RawListing]) -> list[RawListing]:
        """새로운(중복이 아닌) 매물만 필터링"""
        new_listings = []
        for listing in listings:
            if not self.is_duplicate(listing):
                new_listings.append(listing)
                self.mark_seen(listing)

        logger.info(
            "dedup.filter",
            total=len(listings),
            new=len(new_listings),
            duplicates=len(listings) - len(new_listings),
        )
        return new_listings

    def load_seen_ids(self, ids: set[str]) -> None:
        """DB에서 기존 ID 목록 로드"""
        self._seen_ids.update(ids)
