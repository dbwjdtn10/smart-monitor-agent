"""설정 검증 테스트"""

import pytest

from src.config import Settings
from src.exceptions import ConfigurationError


class TestSettingsValidation:
    def test_validate_missing_all(self):
        s = Settings(
            gemini_api_key="",
            telegram_bot_token="",
            telegram_admin_chat_id="",
        )
        errors = s.validate_for_run()
        assert any("GEMINI_API_KEY" in e for e in errors)
        assert any("TELEGRAM_BOT_TOKEN" in e for e in errors)
        assert any("TELEGRAM_ADMIN_CHAT_ID" in e for e in errors)

    def test_validate_invalid_mode(self):
        s = Settings(
            gemini_api_key="test",
            telegram_bot_token="test",
            telegram_admin_chat_id="test",
            bot_mode="invalid_mode",
        )
        errors = s.validate_for_run()
        assert any("BOT_MODE" in e for e in errors)

    def test_validate_invalid_interval(self):
        s = Settings(
            gemini_api_key="test",
            telegram_bot_token="test",
            telegram_admin_chat_id="test",
            crawl_interval_minutes=0,
        )
        errors = s.validate_for_run()
        assert any("CRAWL_INTERVAL_MINUTES" in e for e in errors)

    def test_validate_empty_keywords(self):
        s = Settings(
            gemini_api_key="test",
            telegram_bot_token="test",
            telegram_admin_chat_id="test",
            target_keywords="",
        )
        errors = s.validate_for_run()
        assert any("TARGET_KEYWORDS" in e for e in errors)

    def test_validate_all_valid(self):
        s = Settings(
            gemini_api_key="test-key",
            telegram_bot_token="123:ABC",
            telegram_admin_chat_id="12345",
            bot_mode="used_goods",
            crawl_interval_minutes=5,
            target_keywords="맥북,아이폰",
        )
        errors = s.validate_for_run()
        assert len(errors) == 0

    def test_validate_or_raise_fails(self):
        s = Settings(
            gemini_api_key="",
            telegram_bot_token="",
            telegram_admin_chat_id="",
        )
        with pytest.raises(ConfigurationError, match="설정 검증 실패"):
            s.validate_or_raise()

    def test_validate_or_raise_passes(self):
        s = Settings(
            gemini_api_key="test",
            telegram_bot_token="test",
            telegram_admin_chat_id="test",
            bot_mode="job_posting",
            target_keywords="개발자",
        )
        s.validate_or_raise()  # should not raise
