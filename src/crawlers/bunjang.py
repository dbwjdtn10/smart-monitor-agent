from datetime import UTC, datetime

import httpx
import structlog

from src.config import settings
from src.crawlers.base import BaseCrawler, RawListing
from src.exceptions import CrawlerBlockedError, CrawlerTimeoutError

logger = structlog.get_logger()


class BunjangCrawler(BaseCrawler):
    """번개장터 크롤러 (API 기반)"""

    platform = "bunjang"
    base_url = "https://www.bunjang.co.kr"
    api_url = "https://api.bunjang.co.kr/api"

    def __init__(self, request_delay: float | None = None):
        self.request_delay = request_delay or settings.crawler_request_delay

    async def fetch_listings(self, keyword: str, region: str = "") -> list[RawListing]:
        """번개장터 API로 매물 목록 수집"""
        listings: list[RawListing] = []

        headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
            "Referer": self.base_url,
        }

        params = {
            "q": keyword,
            "order": "date",
            "page": 0,
            "n": 20,
        }

        try:
            async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
                logger.info("bunjang.crawl_start", keyword=keyword, region=region)

                resp = await client.get(f"{self.api_url}/1/find_v2.json", params=params)
                resp.raise_for_status()

                data = resp.json()
                items = data.get("list", [])

                logger.info("bunjang.items_found", count=len(items))

                for item in items:
                    try:
                        listing = self._parse_item(item)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("bunjang.parse_error", error=str(e))
                        continue

        except httpx.TimeoutException as e:
            logger.error("bunjang.timeout", error=str(e))
            raise CrawlerTimeoutError("bunjang", f"API 응답 타임아웃: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code == 403:
                raise CrawlerBlockedError("bunjang", f"접근 차단 (403): {e}") from e
            if e.response.status_code == 429:
                raise CrawlerBlockedError("bunjang", f"요청 제한 (429): {e}") from e
            logger.error("bunjang.http_error", status=e.response.status_code, error=str(e))
        except (CrawlerTimeoutError, CrawlerBlockedError):
            raise
        except Exception as e:
            logger.error("bunjang.crawl_error", error=str(e), error_type=type(e).__name__)

        logger.info("bunjang.crawl_done", keyword=keyword, count=len(listings))
        return listings

    def _parse_item(self, item: dict) -> RawListing | None:
        """API 응답 아이템을 RawListing으로 변환"""
        pid = str(item.get("pid", ""))
        if not pid:
            return None

        title = item.get("name", "").strip()
        if not title:
            return None

        price = int(item.get("price", 0))
        product_image = item.get("product_image", "")
        location = item.get("location", "")

        # 등록 시간 파싱
        update_time = item.get("update_time")
        posted_at = None
        if update_time:
            try:
                posted_at = datetime.fromtimestamp(int(update_time), tz=UTC)
            except (ValueError, TypeError):
                posted_at = datetime.now(UTC)

        return RawListing(
            id=f"bunjang_{pid}",
            platform=self.platform,
            title=title,
            price=price,
            description=item.get("description", ""),
            url=f"{self.base_url}/product/{pid}",
            images=[product_image] if product_image else [],
            location=location,
            posted_at=posted_at or datetime.now(UTC),
            seller_info={
                "uid": item.get("uid", ""),
                "status": item.get("status", ""),
            },
        )
