"""프로덕션 로깅 설정 — 환경별 분기, JSON/콘솔 포맷, 파일 출력"""

import logging
import logging.handlers
import os
import sys
from pathlib import Path

import structlog


def setup_logging(log_level: str = "INFO", log_dir: str = "logs", json_output: bool = False):
    """
    로깅 초기화.

    Args:
        log_level: 로그 레벨 (DEBUG, INFO, WARNING, ERROR)
        log_dir: 로그 파일 디렉토리
        json_output: True면 JSON 포맷 (프로덕션), False면 콘솔 포맷 (개발)
    """
    log_path = Path(log_dir)
    log_path.mkdir(parents=True, exist_ok=True)

    # stdlib 로거 설정 (structlog와 연동)
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # 기존 핸들러 제거
    root_logger.handlers.clear()

    # 콘솔 핸들러
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.DEBUG)
    root_logger.addHandler(console_handler)

    # 파일 핸들러 (로테이션: 10MB x 5개)
    file_handler = logging.handlers.RotatingFileHandler(
        log_path / "bot.log",
        maxBytes=10 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    file_handler.setLevel(logging.DEBUG)
    root_logger.addHandler(file_handler)

    # 에러 전용 파일 핸들러
    error_handler = logging.handlers.RotatingFileHandler(
        log_path / "error.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    error_handler.setLevel(logging.ERROR)
    root_logger.addHandler(error_handler)

    # structlog 프로세서 체인
    shared_processors: list = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
    ]

    if json_output:
        # 프로덕션: JSON 라인 포맷
        structlog.configure(
            processors=[
                *shared_processors,
                structlog.processors.format_exc_info,
                structlog.processors.JSONRenderer(ensure_ascii=False),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(
                getattr(logging, log_level.upper(), logging.INFO)
            ),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )
    else:
        # 개발: 컬러 콘솔 포맷
        structlog.configure(
            processors=[
                *shared_processors,
                structlog.dev.ConsoleRenderer(),
            ],
            wrapper_class=structlog.make_filtering_bound_logger(
                getattr(logging, log_level.upper(), logging.INFO)
            ),
            context_class=dict,
            logger_factory=structlog.PrintLoggerFactory(),
            cache_logger_on_first_use=True,
        )


def setup_from_env():
    """환경변수 기반 로깅 설정"""
    log_level = os.getenv("LOG_LEVEL", "INFO")
    log_dir = os.getenv("LOG_DIR", "logs")
    json_output = os.getenv("LOG_FORMAT", "console").lower() == "json"
    setup_logging(log_level=log_level, log_dir=log_dir, json_output=json_output)
