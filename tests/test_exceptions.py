"""커스텀 예외 계층 테스트"""

import pytest

from src.exceptions import (
    AIQuotaExceededError,
    AIResponseParseError,
    AnalyzerError,
    BotError,
    ConfigurationError,
    CrawlerBlockedError,
    CrawlerError,
    CrawlerParseError,
    CrawlerTimeoutError,
    TelegramSendError,
)


class TestExceptionHierarchy:
    def test_crawler_errors_inherit_from_bot_error(self):
        with pytest.raises(BotError):
            raise CrawlerTimeoutError("danggeun", "타임아웃")

    def test_analyzer_errors_inherit_from_bot_error(self):
        with pytest.raises(BotError):
            raise AIQuotaExceededError("할당량 초과")

    def test_notifier_errors_inherit_from_bot_error(self):
        with pytest.raises(BotError):
            raise TelegramSendError("발송 실패")

    def test_configuration_error_inherit_from_bot_error(self):
        with pytest.raises(BotError):
            raise ConfigurationError("설정 오류")


class TestCrawlerExceptions:
    def test_crawler_error_includes_platform(self):
        err = CrawlerError("bunjang", "API 오류")
        assert "bunjang" in str(err)
        assert err.platform == "bunjang"

    def test_timeout_error(self):
        err = CrawlerTimeoutError("danggeun", "30초 초과")
        assert isinstance(err, CrawlerError)
        assert "danggeun" in str(err)

    def test_parse_error(self):
        err = CrawlerParseError("junggo", "DOM 변경 감지")
        assert isinstance(err, CrawlerError)

    def test_blocked_error(self):
        err = CrawlerBlockedError("amazon", "캡차 감지")
        assert isinstance(err, CrawlerError)


class TestAnalyzerExceptions:
    def test_quota_error(self):
        err = AIQuotaExceededError("분당 15회 초과")
        assert isinstance(err, AnalyzerError)

    def test_parse_error(self):
        err = AIResponseParseError("유효하지 않은 JSON")
        assert isinstance(err, AnalyzerError)


class TestConfigValidation:
    def test_configuration_error_message(self):
        err = ConfigurationError("GEMINI_API_KEY 누락")
        assert "GEMINI_API_KEY" in str(err)
