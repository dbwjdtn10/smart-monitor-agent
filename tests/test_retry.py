"""Retry 데코레이터 테스트"""

import pytest

from src.utils.retry import async_retry


class TestAsyncRetry:
    @pytest.mark.asyncio
    async def test_success_no_retry(self):
        call_count = 0

        @async_retry(max_retries=3, base_delay=0.01)
        async def succeed():
            nonlocal call_count
            call_count += 1
            return "ok"

        result = await succeed()
        assert result == "ok"
        assert call_count == 1

    @pytest.mark.asyncio
    async def test_retry_then_success(self):
        call_count = 0

        @async_retry(max_retries=3, base_delay=0.01)
        async def fail_twice():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                raise ConnectionError("연결 실패")
            return "recovered"

        result = await fail_twice()
        assert result == "recovered"
        assert call_count == 3

    @pytest.mark.asyncio
    async def test_exhaust_retries(self):
        call_count = 0

        @async_retry(max_retries=2, base_delay=0.01)
        async def always_fail():
            nonlocal call_count
            call_count += 1
            raise ValueError("항상 실패")

        with pytest.raises(ValueError, match="항상 실패"):
            await always_fail()

        assert call_count == 3  # 1 initial + 2 retries

    @pytest.mark.asyncio
    async def test_only_retry_specified_exceptions(self):
        call_count = 0

        @async_retry(
            max_retries=3,
            base_delay=0.01,
            retryable_exceptions=(ConnectionError,),
        )
        async def fail_with_value_error():
            nonlocal call_count
            call_count += 1
            raise TypeError("재시도 대상 아님")

        with pytest.raises(TypeError):
            await fail_with_value_error()

        assert call_count == 1  # 재시도 없이 즉시 실패

    @pytest.mark.asyncio
    async def test_on_retry_callback(self):
        retry_log = []

        def log_retry(attempt, exc, delay):
            retry_log.append((attempt, str(exc)))

        @async_retry(
            max_retries=2,
            base_delay=0.01,
            on_retry=log_retry,
        )
        async def fail_once():
            if len(retry_log) == 0:
                raise ConnectionError("첫 시도 실패")
            return "ok"

        result = await fail_once()
        assert result == "ok"
        assert len(retry_log) == 1
        assert retry_log[0][0] == 1

    @pytest.mark.asyncio
    async def test_zero_retries(self):
        call_count = 0

        @async_retry(max_retries=0, base_delay=0.01)
        async def fail():
            nonlocal call_count
            call_count += 1
            raise RuntimeError("실패")

        with pytest.raises(RuntimeError):
            await fail()

        assert call_count == 1
