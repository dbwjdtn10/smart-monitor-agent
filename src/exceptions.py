"""커스텀 예외 계층 — 에러 분류 및 복구 전략 분기"""


class BotError(Exception):
    """모니터링 봇 최상위 예외"""


# ── 크롤링 관련 ──


class CrawlerError(BotError):
    """크롤러 공통 에러"""

    def __init__(self, platform: str, message: str):
        self.platform = platform
        super().__init__(f"[{platform}] {message}")


class CrawlerTimeoutError(CrawlerError):
    """페이지 로드/응답 타임아웃"""


class CrawlerParseError(CrawlerError):
    """DOM 파싱 또는 API 응답 구조 변경"""


class CrawlerBlockedError(CrawlerError):
    """봇 차단 또는 캡차 감지"""


# ── AI 분석 관련 ──


class AnalyzerError(BotError):
    """AI 분석 공통 에러"""


class AIQuotaExceededError(AnalyzerError):
    """Gemini API 무료 tier 할당량 초과"""


class AIResponseParseError(AnalyzerError):
    """AI 응답 JSON 파싱 실패"""


# ── 알림 관련 ──


class NotifierError(BotError):
    """알림 발송 공통 에러"""


class TelegramSendError(NotifierError):
    """Telegram 메시지 발송 실패"""


class DiscordSendError(NotifierError):
    """Discord 웹훅 발송 실패"""


# ── 설정 관련 ──


class ConfigurationError(BotError):
    """필수 설정 누락 또는 잘못된 값"""
