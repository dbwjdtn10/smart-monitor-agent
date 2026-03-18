"""Exponential backoff 재시도 데코레이터"""

import asyncio
import functools
import random
from collections.abc import Callable

import structlog

logger = structlog.get_logger()


def async_retry(
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 60.0,
    exponential_base: float = 2.0,
    retryable_exceptions: tuple[type[Exception], ...] = (Exception,),
    on_retry: Callable | None = None,
):
    """
    비동기 함수용 exponential backoff 재시도 데코레이터.

    Args:
        max_retries: 최대 재시도 횟수
        base_delay: 초기 대기 시간 (초)
        max_delay: 최대 대기 시간 (초)
        exponential_base: 지수 배수
        retryable_exceptions: 재시도 대상 예외 타입
        on_retry: 재시도 시 호출할 콜백 (attempt, exception, delay)
    """

    def decorator(func):
        @functools.wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None

            for attempt in range(max_retries + 1):
                try:
                    return await func(*args, **kwargs)
                except retryable_exceptions as e:
                    last_exception = e

                    if attempt == max_retries:
                        logger.error(
                            "retry.exhausted",
                            func=func.__name__,
                            attempts=max_retries + 1,
                            error=str(e),
                        )
                        raise

                    # jitter 포함 exponential backoff
                    delay = min(
                        base_delay * (exponential_base ** attempt) + random.uniform(0, 1),
                        max_delay,
                    )

                    logger.warning(
                        "retry.attempt",
                        func=func.__name__,
                        attempt=attempt + 1,
                        max_retries=max_retries,
                        delay=round(delay, 2),
                        error=str(e),
                    )

                    if on_retry:
                        on_retry(attempt + 1, e, delay)

                    await asyncio.sleep(delay)

            raise last_exception  # type: ignore[misc]

        return wrapper

    return decorator
