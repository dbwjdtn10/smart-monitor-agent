"""Health check & 메트릭 테스트"""

import pytest

from src.health import ComponentStatus, HealthCheck, PipelineMetrics, PipelineTimer


class TestPipelineMetrics:
    def test_initial_state(self):
        m = PipelineMetrics()
        assert m.total_runs == 0
        assert m.success_rate == 0.0
        assert m.consecutive_failures == 0

    def test_record_success(self):
        m = PipelineMetrics()
        m.record_success(duration=2.5, crawled=100, notified=5)

        assert m.total_runs == 1
        assert m.successful_runs == 1
        assert m.success_rate == 1.0
        assert m.total_listings_crawled == 100
        assert m.total_listings_notified == 5
        assert m.last_run_duration_seconds == 2.5
        assert m.last_error is None
        assert m.consecutive_failures == 0

    def test_record_failure(self):
        m = PipelineMetrics()
        m.record_failure(duration=1.0, error="API timeout")

        assert m.total_runs == 1
        assert m.failed_runs == 1
        assert m.success_rate == 0.0
        assert m.last_error == "API timeout"
        assert m.consecutive_failures == 1

    def test_consecutive_failures_reset_on_success(self):
        m = PipelineMetrics()
        m.record_failure(duration=1.0, error="err1")
        m.record_failure(duration=1.0, error="err2")
        assert m.consecutive_failures == 2

        m.record_success(duration=2.0, crawled=10, notified=1)
        assert m.consecutive_failures == 0

    def test_cumulative_totals(self):
        m = PipelineMetrics()
        m.record_success(duration=1.0, crawled=50, notified=3)
        m.record_success(duration=2.0, crawled=80, notified=5)

        assert m.total_listings_crawled == 130
        assert m.total_listings_notified == 8
        assert m.total_runs == 2

    def test_success_rate_mixed(self):
        m = PipelineMetrics()
        m.record_success(duration=1.0, crawled=10, notified=1)
        m.record_failure(duration=1.0, error="err")
        m.record_success(duration=1.0, crawled=10, notified=1)

        assert m.success_rate == pytest.approx(2 / 3)


class TestHealthCheck:
    def test_initial_healthy(self):
        h = HealthCheck(bot_mode="used_goods")
        assert h.status == ComponentStatus.HEALTHY
        assert h.uptime_seconds >= 0

    def test_degraded_after_two_failures(self):
        h = HealthCheck(bot_mode="used_goods")
        h.metrics.record_failure(1.0, "err1")
        h.metrics.record_failure(1.0, "err2")
        assert h.status == ComponentStatus.DEGRADED

    def test_unhealthy_after_five_failures(self):
        h = HealthCheck(bot_mode="used_goods")
        for i in range(5):
            h.metrics.record_failure(1.0, f"err{i}")
        assert h.status == ComponentStatus.UNHEALTHY

    def test_recovers_to_healthy(self):
        h = HealthCheck(bot_mode="used_goods")
        for i in range(3):
            h.metrics.record_failure(1.0, f"err{i}")
        assert h.status == ComponentStatus.DEGRADED

        h.metrics.record_success(1.0, 10, 1)
        assert h.status == ComponentStatus.HEALTHY

    def test_to_dict(self):
        h = HealthCheck(bot_mode="used_goods")
        h.metrics.record_success(duration=3.5, crawled=50, notified=2)

        data = h.to_dict()
        assert data["status"] == "healthy"
        assert data["bot_mode"] == "used_goods"
        assert data["pipeline"]["total_runs"] == 1
        assert data["pipeline"]["success_rate"] == "100.0%"
        assert data["totals"]["listings_crawled"] == 50

    def test_format_status_message(self):
        h = HealthCheck(bot_mode="used_goods")
        h.metrics.record_success(duration=2.0, crawled=30, notified=3)

        msg = h.format_status_message()
        assert "healthy" in msg
        assert "30" in msg
        assert "100.0%" in msg


class TestPipelineTimer:
    def test_measures_duration(self):
        timer = PipelineTimer()
        with timer:
            pass  # 즉시 완료
        assert timer.duration >= 0
        assert timer.duration < 1.0  # 거의 즉시 완료되어야 함
