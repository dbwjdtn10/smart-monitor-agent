from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RawListing:
    id: str
    platform: str  # "danggeun" | "bunjang" | "junggo"
    title: str
    price: int
    description: str
    url: str
    images: list[str] = field(default_factory=list)
    location: str = ""
    posted_at: datetime | None = None
    seller_info: dict = field(default_factory=dict)


class BaseCrawler(ABC):
    """크롤러 추상 클래스"""

    platform: str = ""
    base_url: str = ""

    @abstractmethod
    async def fetch_listings(self, keyword: str, region: str = "") -> list[RawListing]:
        """매물 목록 수집"""
        ...

    @staticmethod
    def parse_price(text: str) -> int:
        """가격 문자열을 정수로 파싱"""
        cleaned = "".join(c for c in text if c.isdigit())
        return int(cleaned) if cleaned else 0
