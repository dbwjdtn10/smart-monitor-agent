import asyncio
from datetime import UTC, datetime

import structlog
from playwright.async_api import TimeoutError as PlaywrightTimeout
from playwright.async_api import async_playwright

from src.config import settings
from src.crawlers.base import BaseCrawler, RawListing
from src.exceptions import CrawlerBlockedError, CrawlerTimeoutError

logger = structlog.get_logger()


class DanggeunCrawler(BaseCrawler):
    """당근마켓 크롤러 (Playwright 기반 동적 크롤링)"""

    platform = "danggeun"
    base_url = "https://www.daangn.com"
    search_url = "https://www.daangn.com/search"

    def __init__(self, request_delay: float | None = None):
        self.request_delay = request_delay or settings.crawler_request_delay

    async def fetch_listings(self, keyword: str, region: str = "") -> list[RawListing]:
        """당근마켓에서 키워드 기반 매물 목록 수집"""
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

                search_params = f"?query={keyword}"
                if region:
                    search_params += f"&in={region}"

                url = f"{self.search_url}{search_params}"
                logger.info("danggeun.crawl_start", keyword=keyword, region=region, url=url)

                await page.goto(url, wait_until="networkidle", timeout=settings.crawler_timeout_ms)
                await asyncio.sleep(self.request_delay)

                # 매물 카드 요소 수집
                article_cards = await page.query_selector_all("a[data-testid='card-link']")

                if not article_cards:
                    # fallback: 일반적인 링크 구조
                    article_cards = await page.query_selector_all(
                        "article a, [class*='article'] a, [class*='card'] a"
                    )

                logger.info("danggeun.cards_found", count=len(article_cards))

                for card in article_cards[:settings.max_listings_per_crawl]:
                    try:
                        listing = await self._parse_card(card, page)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning("danggeun.parse_error", error=str(e))
                        continue

                await browser.close()

        except PlaywrightTimeout as e:
            logger.error("danggeun.timeout", error=str(e))
            raise CrawlerTimeoutError("danggeun", f"페이지 로드 타임아웃: {e}") from e
        except CrawlerTimeoutError:
            raise
        except Exception as e:
            error_msg = str(e).lower()
            if "captcha" in error_msg or "blocked" in error_msg or "403" in error_msg:
                raise CrawlerBlockedError("danggeun", f"접근 차단: {e}") from e
            logger.error("danggeun.crawl_error", error=str(e), error_type=type(e).__name__)

        logger.info("danggeun.crawl_done", keyword=keyword, count=len(listings))
        return listings

    async def _parse_card(self, card, page) -> RawListing | None:
        """카드 요소에서 매물 정보 파싱"""
        href = await card.get_attribute("href") or ""
        if not href or "/articles/" not in href:
            return None

        # 카드 내부 텍스트 추출
        title_el = await card.query_selector(
            "[class*='title'], [class*='Title'], h2, h3"
        )
        price_el = await card.query_selector(
            "[class*='price'], [class*='Price']"
        )
        location_el = await card.query_selector(
            "[class*='region'], [class*='Region'], [class*='location']"
        )
        img_el = await card.query_selector("img")

        title = (await title_el.inner_text()).strip() if title_el else ""
        price_text = (await price_el.inner_text()).strip() if price_el else "0"
        location = (await location_el.inner_text()).strip() if location_el else ""
        image_url = (await img_el.get_attribute("src")) if img_el else ""

        if not title:
            return None

        # 플랫폼 고유 ID 추출
        platform_id = href.split("/articles/")[-1].split("?")[0].split("/")[0]
        full_url = href if href.startswith("http") else f"{self.base_url}{href}"

        return RawListing(
            id=f"danggeun_{platform_id}",
            platform=self.platform,
            title=title,
            price=self.parse_price(price_text),
            description="",  # 상세 페이지에서 수집
            url=full_url,
            images=[image_url] if image_url else [],
            location=location,
            posted_at=datetime.now(UTC),
            seller_info={},
        )
