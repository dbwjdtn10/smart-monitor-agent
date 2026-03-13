from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # AI (Gemini)
    gemini_api_key: str = ""
    ai_model: str = "gemini-2.0-flash"

    # 봇 모드
    bot_mode: str = "used_goods"  # used_goods | job_posting | price_tracker

    # Telegram
    telegram_bot_token: str = ""
    telegram_admin_chat_id: str = ""

    # 크롤링
    crawl_interval_minutes: int = 5
    crawl_regions: str = "서울,경기"
    target_keywords: str = "맥북,아이폰,PS5,닌텐도"

    # DB
    database_url: str = "sqlite+aiosqlite:///./data/bot.db"

    # 스코어링
    min_deal_score: int = 70
    min_discount_rate: float = 0.15

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def regions_list(self) -> list[str]:
        return [r.strip() for r in self.crawl_regions.split(",") if r.strip()]

    @property
    def keywords_list(self) -> list[str]:
        return [k.strip() for k in self.target_keywords.split(",") if k.strip()]


settings = Settings()
