"""Amazon 가격 크롤러 (Playwright 기반)"""

import asyncio
from datetime import UTC, datetime

import structlog
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright

from src.config import settings
from src.crawlers.base import BaseCrawler, RawListing
from src.exceptions import CrawlerBlockedError, CrawlerTimeoutError

logger = structlog.get_logger()


class AmazonCrawler(BaseCrawler):
    """Amazon 상품 가격 크롤러"""

    platform = "amazon"
    base_url = "https://www.amazon.com"
    search_url = "https://www.amazon.com/s"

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
                    locale="en-US",
                )
                page = await context.new_page()

                url = f"{self.search_url}?k={keyword}&s=price-asc-rank"
                logger.info("amazon.crawl_start", keyword=keyword, url=url)

                await page.goto(url, wait_until="networkidle", timeout=settings.crawler_timeout_ms)
                await asyncio.sleep(self.request_delay)

                cards = await page.query_selector_all("[data-component-type='s-search-result']")
                logger.info("amazon.cards_found", count=len(cards))

                for card in cards[:settings.max_listings_per_crawl]:
                    try:
                        listing = await self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("amazon.parse_error", error=str(e))

                await browser.close()

        except PlaywrightTimeout as e:
            raise CrawlerTimeoutError("amazon", f"페이지 로드 타임아웃: {e}") from e
        except CrawlerTimeoutError:
            raise
        except Exception as e:
            error_msg = str(e).lower()
            if "captcha" in error_msg or "blocked" in error_msg or "403" in error_msg:
                raise CrawlerBlockedError("amazon", f"접근 차단: {e}") from e
            logger.error("amazon.crawl_error", error=str(e), error_type=type(e).__name__)

        logger.info("amazon.crawl_done", keyword=keyword, count=len(listings))
        return listings

    async def _parse_card(self, card) -> RawListing | None:
        asin = await card.get_attribute("data-asin") or ""
        if not asin:
            return None

        title_el = await card.query_selector("h2 a span, .a-text-normal")
        price_whole = await card.query_selector(".a-price-whole")
        price_frac = await card.query_selector(".a-price-fraction")
        img_el = await card.query_selector(".s-image")

        title = (await title_el.inner_text()).strip() if title_el else ""
        if not title:
            return None

        # 가격: 센트 단위로 저장 (예: $29.99 → 2999)
        whole = (
            (await price_whole.inner_text()).strip().replace(",", "").replace(".", "")
            if price_whole
            else "0"
        )
        frac = (await price_frac.inner_text()).strip() if price_frac else "00"
        price_cents = int(whole) * 100 + int(frac) if whole.isdigit() else 0

        image_url = await img_el.get_attribute("src") if img_el else ""

        return RawListing(
            id=f"amazon_{asin}",
            platform=self.platform,
            title=title,
            price=price_cents,  # 센트 단위
            description="",
            url=f"{self.base_url}/dp/{asin}",
            images=[image_url] if image_url else [],
            location="US",
            posted_at=datetime.now(UTC),
            seller_info={"asin": asin},
        )
