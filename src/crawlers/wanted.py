"""원티드 채용공고 크롤러 (API 기반)"""

from datetime import datetime, timezone

import httpx
import structlog

from src.crawlers.base import BaseCrawler, RawListing

logger = structlog.get_logger()


class WantedCrawler(BaseCrawler):
    """원티드 채용공고 크롤러"""

    platform = "wanted"
    base_url = "https://www.wanted.co.kr"
    api_url = "https://www.wanted.co.kr/api/v4/jobs"

    def __init__(self, request_delay: float = 2.0):
        self.request_delay = request_delay

    async def fetch_listings(self, keyword: str, region: str = "") -> list[RawListing]:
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
            "search": keyword,
            "country": "kr",
            "job_sort": "job.latest_order",
            "limit": 20,
            "offset": 0,
        }

        if region:
            params["locations"] = region

        try:
            async with httpx.AsyncClient(headers=headers, timeout=15.0) as client:
                logger.info("wanted.crawl_start", keyword=keyword)
                resp = await client.get(self.api_url, params=params)
                resp.raise_for_status()
                data = resp.json()

                for item in data.get("data", []):
                    try:
                        listing = self._parse_item(item)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("wanted.parse_error", error=str(e))

        except Exception as e:
            logger.error("wanted.crawl_error", error=str(e))

        logger.info("wanted.crawl_done", keyword=keyword, count=len(listings))
        return listings

    def _parse_item(self, item: dict) -> RawListing | None:
        job_id = str(item.get("id", ""))
        if not job_id:
            return None

        company = item.get("company", {})
        company_name = company.get("name", "")
        position = item.get("position", "")
        title = f"[{company_name}] {position}" if company_name else position

        # 연봉 (만원 단위)
        reward = item.get("reward", {})
        salary_min = reward.get("formatted_total", 0) if reward else 0

        location_info = item.get("address", {})
        location = location_info.get("full_location", "") if location_info else ""

        return RawListing(
            id=f"wanted_{job_id}",
            platform=self.platform,
            title=title,
            price=salary_min if isinstance(salary_min, int) else 0,
            description=item.get("body", ""),
            url=f"{self.base_url}/wd/{job_id}",
            images=[company.get("logo_img", {}).get("origin", "")] if company.get("logo_img") else [],
            location=location,
            posted_at=datetime.now(timezone.utc),
            seller_info={
                "company": company_name,
                "industry": company.get("industry_name", ""),
            },
        )
