"""AliExpress 가격 크롤러 (Playwright 기반)"""

import asyncio
from datetime import UTC, datetime

import structlog
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright

from src.config import settings
from src.crawlers.base import BaseCrawler, RawListing
from src.exceptions import CrawlerBlockedError, CrawlerTimeoutError

logger = structlog.get_logger()


class AliExpressCrawler(BaseCrawler):
    """AliExpress 상품 가격 크롤러"""

    platform = "aliexpress"
    base_url = "https://www.aliexpress.com"
    search_url = "https://www.aliexpress.com/wholesale"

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

                url = f"{self.search_url}?SearchText={keyword}&SortType=price_asc"
                logger.info("aliexpress.crawl_start", keyword=keyword, url=url)

                await page.goto(url, wait_until="networkidle", timeout=settings.crawler_timeout_ms)
                await asyncio.sleep(self.request_delay)

                selectors = (
                    "[class*='search-item-card'],"
                    " [class*='product-card'],"
                    " .list--gallery--C2f2tvm a"
                )
                cards = await page.query_selector_all(selectors)
                logger.info("aliexpress.cards_found", count=len(cards))

                for card in cards[:settings.max_listings_per_crawl]:
                    try:
                        listing = await self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("aliexpress.parse_error", error=str(e))

                await browser.close()

        except PlaywrightTimeout as e:
            raise CrawlerTimeoutError("aliexpress", f"페이지 로드 타임아웃: {e}") from e
        except CrawlerTimeoutError:
            raise
        except Exception as e:
            error_msg = str(e).lower()
            if "captcha" in error_msg or "blocked" in error_msg or "403" in error_msg:
                raise CrawlerBlockedError("aliexpress", f"접근 차단: {e}") from e
            logger.error("aliexpress.crawl_error", error=str(e), error_type=type(e).__name__)

        logger.info("aliexpress.crawl_done", keyword=keyword, count=len(listings))
        return listings

    async def _parse_card(self, card) -> RawListing | None:
        href_el = await card.query_selector("a[href*='/item/']")
        if not href_el:
            href_el = card if await card.get_attribute("href") else None
        if not href_el:
            return None

        href = await href_el.get_attribute("href") or ""
        if "/item/" not in href:
            return None

        title_el = await card.query_selector(
            "[class*='title'], [class*='Title'], h3, h1"
        )
        price_el = await card.query_selector(
            "[class*='price'], [class*='Price']"
        )
        img_el = await card.query_selector("img")

        title = (await title_el.inner_text()).strip() if title_el else ""
        price_text = (await price_el.inner_text()).strip() if price_el else "0"
        image_url = await img_el.get_attribute("src") if img_el else ""

        if not title:
            return None

        # 가격 파싱 (센트 단위)
        price_cents = self._parse_usd_price(price_text)

        # 상품 ID 추출
        item_id = href.split("/item/")[-1].split(".")[0].split("?")[0]
        full_url = href if href.startswith("http") else f"https:{href}"

        return RawListing(
            id=f"aliexpress_{item_id}",
            platform=self.platform,
            title=title,
            price=price_cents,
            description="",
            url=full_url,
            images=[image_url] if image_url else [],
            location="CN",
            posted_at=datetime.now(UTC),
            seller_info={},
        )

    @staticmethod
    def _parse_usd_price(text: str) -> int:
        """USD 가격 문자열 → 센트 단위 정수"""
        import re
        match = re.search(r"[\d,]+\.?\d*", text.replace(",", ""))
        if match:
            try:
                return int(float(match.group()) * 100)
            except ValueError:
                return 0
        return 0
