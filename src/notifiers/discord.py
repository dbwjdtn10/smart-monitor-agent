import httpx
import structlog

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import RawListing
from src.notifiers.base import BaseNotifier

logger = structlog.get_logger()


class DiscordNotifier(BaseNotifier):
    """Discord 웹훅 알림"""

    def __init__(self, webhook_url: str):
        self.webhook_url = webhook_url

    async def send_deal_alert(
        self, listing: RawListing, score: DealScore, message: str | None = None
    ) -> bool:
        """급매 알림 발송"""
        text = message or self.format_deal_message(listing, score)
        return await self.send_text(text)

    async def send_text(self, text: str) -> bool:
        """텍스트 메시지 발송"""
        payload = {"content": text}

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(self.webhook_url, json=payload)
                resp.raise_for_status()
            logger.info("discord.sent", length=len(text))
            return True
        except Exception as e:
            logger.error("discord.send_error", error=str(e))
            return False
