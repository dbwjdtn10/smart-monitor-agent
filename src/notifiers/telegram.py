import structlog
from telegram import Bot
from telegram.error import RetryAfter, TimedOut

from src.analyzers.deal_scorer import DealScore
from src.config import settings
from src.crawlers.base import RawListing
from src.exceptions import TelegramSendError
from src.notifiers.base import BaseNotifier
from src.utils.retry import async_retry

logger = structlog.get_logger()


class TelegramNotifier(BaseNotifier):
    """Telegram 봇 알림"""

    def __init__(self, bot_token: str | None = None, chat_id: str | None = None):
        self.bot_token = bot_token or settings.telegram_bot_token
        self.chat_id = chat_id or settings.telegram_admin_chat_id
        self.bot = Bot(token=self.bot_token)

    async def send_deal_alert(
        self, listing: RawListing, score: DealScore, message: str | None = None
    ) -> bool:
        """알림 발송 (유즈케이스 메시지 우선 사용)"""
        text = message or self.format_deal_message(listing, score)
        return await self.send_text(text)

    @async_retry(
        max_retries=2,
        base_delay=3.0,
        retryable_exceptions=(RetryAfter, TimedOut, TelegramSendError),
    )
    async def send_text(self, text: str) -> bool:
        try:
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=text,
                disable_web_page_preview=False,
            )
            logger.info("telegram.sent", chat_id=self.chat_id, length=len(text))
            return True
        except (RetryAfter, TimedOut):
            raise  # retry 대상 — 재시도
        except Exception as e:
            logger.error("telegram.send_error", error=str(e), chat_id=self.chat_id)
            return False

    async def send_deal_alert_with_image(
        self, listing: RawListing, score: DealScore, message: str | None = None
    ) -> bool:
        text = message or self.format_deal_message(listing, score)
        try:
            if listing.images:
                await self.bot.send_photo(
                    chat_id=self.chat_id,
                    photo=listing.images[0],
                    caption=text[:1024],
                )
            else:
                await self.bot.send_message(chat_id=self.chat_id, text=text)
            logger.info("telegram.sent_with_image", title=listing.title[:30])
            return True
        except Exception as e:
            logger.error("telegram.send_error", error=str(e))
            return await self.send_text(text)
