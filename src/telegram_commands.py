"""Telegram 봇 명령어 핸들러 — 유저 필터 관리"""

import structlog
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from src.config import settings
from src.health import HealthCheck
from src.storage.repository import Repository

logger = structlog.get_logger()

# 대화 상태
SET_KEYWORDS, SET_MAX_PRICE, SET_DISCOUNT, SET_LOCATIONS = range(4)


class TelegramCommandHandler:
    """Telegram 봇 명령어 처리"""

    def __init__(self, repo: Repository, health: HealthCheck | None = None):
        self.repo = repo
        self.health = health

    def register(self, app: Application) -> None:
        """핸들러 등록"""
        # 기본 명령어
        app.add_handler(CommandHandler("start", self.cmd_start))
        app.add_handler(CommandHandler("help", self.cmd_help))
        app.add_handler(CommandHandler("status", self.cmd_status))
        app.add_handler(CommandHandler("health", self.cmd_health))
        app.add_handler(CommandHandler("myfilter", self.cmd_myfilter))
        app.add_handler(CommandHandler("enable", self.cmd_enable))
        app.add_handler(CommandHandler("disable", self.cmd_disable))
        app.add_handler(CommandHandler("delete", self.cmd_delete))
        app.add_handler(CommandHandler("top", self.cmd_top_deals))

        # 필터 설정 대화
        conv_handler = ConversationHandler(
            entry_points=[CommandHandler("setfilter", self.filter_start)],
            states={
                SET_KEYWORDS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.filter_keywords)
                ],
                SET_MAX_PRICE: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.filter_max_price)
                ],
                SET_DISCOUNT: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.filter_discount)
                ],
                SET_LOCATIONS: [
                    MessageHandler(filters.TEXT & ~filters.COMMAND, self.filter_locations)
                ],
            },
            fallbacks=[CommandHandler("cancel", self.filter_cancel)],
        )
        app.add_handler(conv_handler)

    # ── 기본 명령어 ──

    async def cmd_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        await update.message.reply_text(
            "🤖 중고거래 급매물 스나이핑 봇에 오신 것을 환영합니다!\n\n"
            "이 봇은 당근마켓, 번개장터, 중고나라에서\n"
            "급매물을 AI로 분석하여 알림을 보내드립니다.\n\n"
            "📋 명령어 목록:\n"
            "/setfilter — 알림 필터 설정\n"
            "/myfilter — 현재 필터 확인\n"
            "/enable — 알림 켜기\n"
            "/disable — 알림 끄기\n"
            "/delete — 필터 삭제\n"
            "/top — 최근 인기 딜 보기\n"
            "/status — 봇 상태 확인\n"
            "/help — 도움말"
        )
        logger.info("cmd.start", chat_id=chat_id)

    async def cmd_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.message.reply_text(
            "📖 사용법\n\n"
            "1️⃣ /setfilter 로 관심 키워드, 가격, 지역을 설정하세요\n"
            "2️⃣ 설정한 조건에 맞는 급매물이 발견되면 자동으로 알림이 옵니다\n"
            "3️⃣ /disable 으로 알림을 일시 중지할 수 있습니다\n\n"
            "💡 팁:\n"
            "- 키워드는 쉼표로 여러 개 설정 가능 (예: 맥북,아이폰,PS5)\n"
            "- AI가 시세 대비 할인율을 자동 계산합니다\n"
            "- score 70 이상이면 좋은 딜입니다"
        )

    async def cmd_status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        stats = await self.repo.get_listing_stats()
        msg = (
            "📊 봇 상태\n\n"
            f"📦 수집된 매물: {stats['total_listings']:,}개\n"
            f"🔍 AI 분석 완료: {stats['scored_listings']:,}개\n"
            f"📨 발송된 알림: {stats['notified_listings']:,}개\n"
            f"⭐ 평균 딜 스코어: {stats['avg_deal_score']}/100\n\n"
            f"⏱️ 크롤링 주기: {settings.crawl_interval_minutes}분\n"
            f"🔑 키워드: {settings.target_keywords}\n"
            f"📍 지역: {settings.crawl_regions}"
        )
        if self.health:
            msg += f"\n\n{self.health.format_status_message()}"
        await update.message.reply_text(msg)

    async def cmd_health(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self.health:
            await update.message.reply_text("⚠️ 헬스체크 정보를 사용할 수 없습니다.")
            return
        await update.message.reply_text(self.health.format_status_message())

    async def cmd_myfilter(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        user_filter = await self.repo.get_user_filter(chat_id)

        if not user_filter:
            await update.message.reply_text(
                "❌ 설정된 필터가 없습니다.\n/setfilter 로 필터를 설정하세요."
            )
            return

        keywords = ", ".join(user_filter.keywords) if user_filter.keywords else "없음"
        locations = ", ".join(user_filter.locations) if user_filter.locations else "전체"
        max_price = f"{user_filter.max_price:,}원" if user_filter.max_price else "제한 없음"
        discount = (
            f"{user_filter.min_discount_rate:.0%}"
            if user_filter.min_discount_rate
            else "제한 없음"
        )
        status = "✅ 활성" if user_filter.is_active else "⏸️ 비활성"

        await update.message.reply_text(
            f"🔔 내 알림 필터\n\n"
            f"상태: {status}\n"
            f"🔑 키워드: {keywords}\n"
            f"💰 최대 가격: {max_price}\n"
            f"📉 최소 할인율: {discount}\n"
            f"📍 지역: {locations}\n"
            f"🔔 알림 빈도: {user_filter.notify_frequency}"
        )

    async def cmd_enable(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        success = await self.repo.toggle_user_filter(chat_id, active=True)
        if success:
            await update.message.reply_text("✅ 알림이 활성화되었습니다.")
        else:
            await update.message.reply_text("❌ 필터가 없습니다. /setfilter 로 먼저 설정하세요.")

    async def cmd_disable(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        success = await self.repo.toggle_user_filter(chat_id, active=False)
        if success:
            await update.message.reply_text(
                "⏸️ 알림이 비활성화되었습니다. /enable 으로 다시 켤 수 있습니다."
            )
        else:
            await update.message.reply_text("❌ 필터가 없습니다.")

    async def cmd_delete(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = str(update.effective_chat.id)
        success = await self.repo.delete_user_filter(chat_id)
        if success:
            await update.message.reply_text("🗑️ 필터가 삭제되었습니다.")
        else:
            await update.message.reply_text("❌ 삭제할 필터가 없습니다.")

    async def cmd_top_deals(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        deals = await self.repo.get_top_deals(limit=5)
        if not deals:
            await update.message.reply_text("📭 아직 분석된 매물이 없습니다.")
            return

        lines = ["🏆 최근 인기 딜 TOP 5\n"]
        for i, deal in enumerate(deals, 1):
            score = deal.deal_score or 0
            discount = f"-{deal.discount_rate:.0%}" if deal.discount_rate else ""
            lines.append(
                f"{i}. [{score}점] {deal.title[:30]}\n"
                f"   💰 {deal.price:,}원 {discount}\n"
                f"   🔗 {deal.url}\n"
            )
        await update.message.reply_text("\n".join(lines))

    # ── 필터 설정 대화 ──

    async def filter_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        await update.message.reply_text(
            "🔧 알림 필터 설정을 시작합니다.\n\n"
            "관심 키워드를 쉼표로 구분하여 입력하세요.\n"
            "예: 맥북,아이폰,PS5,닌텐도\n\n"
            "/cancel 로 취소할 수 있습니다."
        )
        return SET_KEYWORDS

    async def filter_keywords(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        keywords = [k.strip() for k in update.message.text.split(",") if k.strip()]
        context.user_data["filter_keywords"] = keywords
        await update.message.reply_text(
            f"✅ 키워드: {', '.join(keywords)}\n\n"
            "최대 가격을 입력하세요 (숫자만, 원 단위).\n"
            "예: 500000\n"
            "제한 없음: 0"
        )
        return SET_MAX_PRICE

    async def filter_max_price(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        try:
            price = int(update.message.text.replace(",", "").replace("원", ""))
            context.user_data["filter_max_price"] = price if price > 0 else None
        except ValueError:
            await update.message.reply_text("❌ 숫자로 입력해주세요. 다시 시도:")
            return SET_MAX_PRICE

        price_text = f"{price:,}원" if price > 0 else "제한 없음"
        await update.message.reply_text(
            f"✅ 최대 가격: {price_text}\n\n"
            "최소 할인율을 입력하세요 (%, 숫자만).\n"
            "예: 15 (시세 대비 15% 이상 할인만 알림)\n"
            "제한 없음: 0"
        )
        return SET_DISCOUNT

    async def filter_discount(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        try:
            discount = float(update.message.text.replace("%", ""))
            context.user_data["filter_discount"] = discount / 100 if discount > 0 else None
        except ValueError:
            await update.message.reply_text("❌ 숫자로 입력해주세요. 다시 시도:")
            return SET_DISCOUNT

        discount_text = f"{discount}%" if discount > 0 else "제한 없음"
        await update.message.reply_text(
            f"✅ 최소 할인율: {discount_text}\n\n"
            "관심 지역을 쉼표로 구분하여 입력하세요.\n"
            "예: 서울,경기,인천\n"
            "전체 지역: 0"
        )
        return SET_LOCATIONS

    async def filter_locations(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        chat_id = str(update.effective_chat.id)
        text = update.message.text.strip()

        locations = (
            [] if text == "0"
            else [loc.strip() for loc in text.split(",") if loc.strip()]
        )

        keywords = context.user_data.get("filter_keywords", [])
        max_price = context.user_data.get("filter_max_price")
        min_discount = context.user_data.get("filter_discount")

        await self.repo.save_user_filter(
            chat_id=chat_id,
            keywords=keywords,
            max_price=max_price,
            min_discount_rate=min_discount,
            locations=locations,
        )

        locations_text = ", ".join(locations) if locations else "전체"
        await update.message.reply_text(
            "✅ 필터 설정 완료!\n\n"
            f"🔑 키워드: {', '.join(keywords)}\n"
            f"💰 최대 가격: {f'{max_price:,}원' if max_price else '제한 없음'}\n"
            f"📉 최소 할인율: {f'{min_discount:.0%}' if min_discount else '제한 없음'}\n"
            f"📍 지역: {locations_text}\n\n"
            "조건에 맞는 급매물이 발견되면 바로 알림을 보내드립니다! 🔔"
        )

        context.user_data.clear()
        logger.info("filter.saved", chat_id=chat_id, keywords=keywords)
        return ConversationHandler.END

    async def filter_cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
        context.user_data.clear()
        await update.message.reply_text("❌ 필터 설정이 취소되었습니다.")
        return ConversationHandler.END
