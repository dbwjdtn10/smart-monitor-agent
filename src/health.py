"""Health check & 파이프라인 메트릭 수집"""

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum


class ComponentStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"


@dataclass
class PipelineMetrics:
    """파이프라인 실행 메트릭"""

    total_runs: int = 0
    successful_runs: int = 0
    failed_runs: int = 0
    total_listings_crawled: int = 0
    total_listings_notified: int = 0
    last_run_at: datetime | None = None
    last_run_duration_seconds: float = 0.0
    last_error: str | None = None
    consecutive_failures: int = 0

    @property
    def success_rate(self) -> float:
        if self.total_runs == 0:
            return 0.0
        return self.successful_runs / self.total_runs

    def record_success(self, duration: float, crawled: int, notified: int) -> None:
        self.total_runs += 1
        self.successful_runs += 1
        self.last_run_at = datetime.now(UTC)
        self.last_run_duration_seconds = round(duration, 2)
        self.total_listings_crawled += crawled
        self.total_listings_notified += notified
        self.last_error = None
        self.consecutive_failures = 0

    def record_failure(self, duration: float, error: str) -> None:
        self.total_runs += 1
        self.failed_runs += 1
        self.last_run_at = datetime.now(UTC)
        self.last_run_duration_seconds = round(duration, 2)
        self.last_error = error
        self.consecutive_failures += 1


@dataclass
class HealthCheck:
    """시스템 헬스체크"""

    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    bot_mode: str = ""
    metrics: PipelineMetrics = field(default_factory=PipelineMetrics)

    @property
    def uptime_seconds(self) -> float:
        return (datetime.now(UTC) - self.started_at).total_seconds()

    @property
    def status(self) -> ComponentStatus:
        if self.metrics.consecutive_failures >= 5:
            return ComponentStatus.UNHEALTHY
        if self.metrics.consecutive_failures >= 2:
            return ComponentStatus.DEGRADED
        return ComponentStatus.HEALTHY

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "uptime_seconds": round(self.uptime_seconds, 1),
            "bot_mode": self.bot_mode,
            "pipeline": {
                "total_runs": self.metrics.total_runs,
                "success_rate": f"{self.metrics.success_rate:.1%}",
                "consecutive_failures": self.metrics.consecutive_failures,
                "last_run_at": (
                    self.metrics.last_run_at.isoformat() if self.metrics.last_run_at else None
                ),
                "last_run_duration_seconds": self.metrics.last_run_duration_seconds,
                "last_error": self.metrics.last_error,
            },
            "totals": {
                "listings_crawled": self.metrics.total_listings_crawled,
                "listings_notified": self.metrics.total_listings_notified,
            },
        }

    def format_status_message(self) -> str:
        """Telegram /status 명령에 사용할 포맷된 메시지"""
        status_emoji = {
            ComponentStatus.HEALTHY: "🟢",
            ComponentStatus.DEGRADED: "🟡",
            ComponentStatus.UNHEALTHY: "🔴",
        }

        uptime_hours = self.uptime_seconds / 3600
        m = self.metrics

        msg = (
            f"{status_emoji[self.status]} 시스템 상태: {self.status.value}\n\n"
            f"⏱️ 업타임: {uptime_hours:.1f}시간\n"
            f"🔄 파이프라인 실행: {m.total_runs}회\n"
            f"✅ 성공률: {m.success_rate:.1%}\n"
            f"📦 총 수집: {m.total_listings_crawled:,}건\n"
            f"📨 총 알림: {m.total_listings_notified:,}건\n"
        )

        if m.last_run_at:
            msg += f"🕐 마지막 실행: {m.last_run_at.strftime('%H:%M:%S')}\n"
            msg += f"⏰ 소요 시간: {m.last_run_duration_seconds:.1f}초\n"

        if m.last_error:
            msg += f"\n⚠️ 마지막 에러: {m.last_error[:100]}\n"

        return msg


class PipelineTimer:
    """파이프라인 실행 시간 측정 컨텍스트 매니저"""

    def __init__(self):
        self._start: float = 0.0
        self.duration: float = 0.0

    def __enter__(self):
        self._start = time.monotonic()
        return self

    def __exit__(self, *args):
        self.duration = time.monotonic() - self._start
