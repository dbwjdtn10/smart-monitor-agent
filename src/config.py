from pydantic_settings import BaseSettings

from src.exceptions import ConfigurationError

VALID_MODES = {"used_goods", "job_posting", "price_tracker"}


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
    crawler_timeout_ms: int = 30000
    crawler_request_delay: float = 3.0
    max_listings_per_crawl: int = 20

    # DB
    database_url: str = "sqlite+aiosqlite:///./data/bot.db"

    # 스코어링
    min_deal_score: int = 70
    min_discount_rate: float = 0.15

    # 로깅
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_format: str = "console"  # console | json

    # 프롬프트
    prompts_dir: str = "prompts"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def regions_list(self) -> list[str]:
        return [r.strip() for r in self.crawl_regions.split(",") if r.strip()]

    @property
    def keywords_list(self) -> list[str]:
        return [k.strip() for k in self.target_keywords.split(",") if k.strip()]

    def validate_for_run(self) -> list[str]:
        """실행 전 필수 설정 검증. 누락 항목 목록 반환."""
        errors: list[str] = []

        if not self.gemini_api_key:
            errors.append("GEMINI_API_KEY 누락")
        if not self.telegram_bot_token:
            errors.append("TELEGRAM_BOT_TOKEN 누락")
        if not self.telegram_admin_chat_id:
            errors.append("TELEGRAM_ADMIN_CHAT_ID 누락")
        if self.bot_mode not in VALID_MODES:
            errors.append(
                f"BOT_MODE '{self.bot_mode}' 유효하지 않음 (가능: {', '.join(VALID_MODES)})"
            )
        if self.crawl_interval_minutes < 1:
            errors.append("CRAWL_INTERVAL_MINUTES는 1 이상이어야 합니다")
        if not self.keywords_list:
            errors.append("TARGET_KEYWORDS가 비어있습니다")

        return errors

    def validate_or_raise(self) -> None:
        """검증 실패 시 ConfigurationError 발생"""
        errors = self.validate_for_run()
        if errors:
            raise ConfigurationError(
                "설정 검증 실패:\n" + "\n".join(f"  - {e}" for e in errors)
            )


settings = Settings()
