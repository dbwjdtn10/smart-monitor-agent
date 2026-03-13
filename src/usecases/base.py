"""유즈케이스 베이스 클래스 — 플러그인 아키텍처의 핵심"""

from abc import ABC, abstractmethod

from src.analyzers.deal_scorer import DealScore
from src.crawlers.base import BaseCrawler, RawListing


class BaseUseCase(ABC):
    """
    모니터링 유즈케이스 추상 클래스.

    새로운 유즈케이스를 추가하려면:
    1. BaseUseCase를 상속
    2. 필수 메서드 구현
    3. USECASE_REGISTRY에 등록 (usecases/__init__.py)
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """유즈케이스 이름 (예: '중고거래 급매물 모니터링')"""
        ...

    @property
    @abstractmethod
    def mode(self) -> str:
        """유즈케이스 모드 키 (예: 'used_goods')"""
        ...

    @property
    @abstractmethod
    def default_keywords(self) -> list[str]:
        """기본 검색 키워드"""
        ...

    @abstractmethod
    def get_crawlers(self) -> list[BaseCrawler]:
        """이 유즈케이스에서 사용할 크롤러 목록"""
        ...

    @abstractmethod
    def get_signal_patterns(self) -> dict[str, list[str]]:
        """
        시그널 패턴 반환.
        {"urgent": [...], "positive": [...]}
        """
        ...

    @abstractmethod
    def format_alert(self, listing: RawListing, score: DealScore) -> str:
        """Telegram 알림 메시지 포맷"""
        ...

    @property
    def min_signal_score(self) -> int:
        """AI 분석 대상 최소 시그널 점수"""
        return 20

    @property
    def platform_names(self) -> dict[str, str]:
        """플랫폼 코드 → 표시명 매핑"""
        return {}
