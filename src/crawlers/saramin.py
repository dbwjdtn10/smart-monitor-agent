"""사람인 채용공고 크롤러 (Playwright 기반)"""

import asyncio
from datetime import UTC, datetime

import structlog
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright

from src.config import settings
from src.crawlers.base import BaseCrawler, RawListing
from src.exceptions import CrawlerBlockedError, CrawlerTimeoutError

logger = structlog.get_logger()


class SaraminCrawler(BaseCrawler):
    """사람인 채용공고 크롤러"""

    platform = "saramin"
    base_url = "https://www.saramin.co.kr"
    search_url = "https://www.saramin.co.kr/zf_user/search/recruit"

    def __init__(self, request_delay: float | None = None):
        self.request_delay = request_delay or settings.crawler_request_delay

    async def fetch_listings(self, keyword: str, region: str = "") -> list[RawListing]:
        listings: list[RawListing] = []

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/131.0.0.0 Safari/537.36"
                    ),
                    locale="ko-KR",
                )
                page = await context.new_page()

                url = f"{self.search_url}?searchword={keyword}&recruitSort=relation"
                logger.info("saramin.crawl_start", keyword=keyword, url=url)

                await page.goto(url, wait_until="networkidle", timeout=settings.crawler_timeout_ms)
                await asyncio.sleep(self.request_delay)

                cards = await page.query_selector_all(".item_recruit")
                logger.info("saramin.cards_found", count=len(cards))

                for card in cards[:settings.max_listings_per_crawl]:
                    try:
                        listing = await self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("saramin.parse_error", error=str(e))

                await browser.close()

        except PlaywrightTimeout as e:
            raise CrawlerTimeoutError("saramin", f"페이지 로드 타임아웃: {e}") from e
        except CrawlerTimeoutError:
            raise
        except Exception as e:
            error_msg = str(e).lower()
            if "captcha" in error_msg or "blocked" in error_msg or "403" in error_msg:
                raise CrawlerBlockedError("saramin", f"접근 차단: {e}") from e
            logger.error("saramin.crawl_error", error=str(e), error_type=type(e).__name__)

        logger.info("saramin.crawl_done", keyword=keyword, count=len(listings))
        return listings

    async def _parse_card(self, card) -> RawListing | None:
        company_el = await card.query_selector(".corp_name a")
        title_el = await card.query_selector(".job_tit a")
        condition_el = await card.query_selector(".job_condition")

        if not title_el:
            return None

        company = (await company_el.inner_text()).strip() if company_el else ""
        title = (await title_el.inner_text()).strip()
        href = await title_el.get_attribute("href") or ""
        conditions = (await condition_el.inner_text()).strip() if condition_el else ""

        if not title or not href:
            return None

        full_title = f"[{company}] {title}" if company else title

        # 급여 파싱 시도
        salary = 0
        for part in conditions.split("\n"):
            part = part.strip()
            if "만원" in part or "억" in part:
                salary = self.parse_price(part)

        rec_id = href.split("rec_idx=")[-1].split("&")[0] if "rec_idx=" in href else href
        full_url = href if href.startswith("http") else f"{self.base_url}{href}"

        return RawListing(
            id=f"saramin_{rec_id}",
            platform=self.platform,
            title=full_title,
            price=salary,
            description=conditions,
            url=full_url,
            location="",
            posted_at=datetime.now(UTC),
            seller_info={"company": company},
        )
