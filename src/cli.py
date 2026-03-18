"""CLI 도구 — 수동 테스트 및 관리용"""

import argparse
import asyncio
import sys

import structlog

from src.exceptions import BotError, ConfigurationError, CrawlerError
from src.logging_config import setup_logging
from src.usecases import USECASE_REGISTRY

setup_logging(log_level="WARNING")

logger = structlog.get_logger()

AVAILABLE_MODES = list(USECASE_REGISTRY.keys())


async def cmd_crawl(args):
    """수동 크롤링 실행"""
    from src.usecases import get_usecase

    usecase = get_usecase(args.mode)
    crawlers = {c.platform: c for c in usecase.get_crawlers()}

    if args.platform and args.platform not in crawlers:
        print(f"❌ [{args.mode}] 지원 플랫폼: {', '.join(crawlers.keys())}")
        return

    targets = [crawlers[args.platform]] if args.platform else list(crawlers.values())

    for crawler in targets:
        print(f"🔍 [{crawler.platform}] '{args.keyword}' 크롤링 시작...")
        try:
            listings = await crawler.fetch_listings(args.keyword, args.region)
        except CrawlerError as e:
            print(f"  ❌ 크롤링 실패: {e}")
            continue

        print(f"  📦 수집: {len(listings)}개\n")
        for i, listing in enumerate(listings, 1):
            print(f"  {i}. {listing.title}")
            print(f"     💰 {listing.price:,} | 📍 {listing.location or '미상'}")
            print(f"     🔗 {listing.url}")
            print()


async def cmd_analyze(args):
    """수동 AI 분석"""
    from src.analyzers.deal_scorer import DealScorer
    from src.analyzers.signal_detector import SignalDetector
    from src.crawlers.base import RawListing
    from src.usecases import get_usecase

    usecase = get_usecase(args.mode)

    listing = RawListing(
        id="manual_test",
        platform="manual",
        title=args.title,
        price=args.price,
        description=args.description or "",
        url="",
    )

    detector = SignalDetector(patterns=usecase.get_signal_patterns())
    signals = detector.detect_signals(listing)
    print(f"📡 시그널 점수: {signals['signal_score']}/100")
    print(f"   긴급 시그널: {signals['urgent_signals']}")
    print(f"   긍정 시그널: {signals['condition_signals']}")
    print()

    if not args.skip_ai:
        scorer = DealScorer(mode=args.mode)
        print("🤖 Gemini AI 분석 중...")
        score = await scorer.score_safe(listing)
        print("\n📊 AI 분석 결과:")
        print(f"   종합 점수: {score.score}/100")
        print(f"   시세 추정: {score.market_price_estimate:,}")
        print(f"   할인율: {score.discount_rate:.0%}")
        print(f"   리스크: {score.risk_level}")
        print(f"   판단 근거: {score.reasoning}")
        print(f"   태그: {score.tags}")


async def cmd_pipeline(args):
    """파이프라인 1회 실행"""
    from src.main import MonitoringBot

    bot = MonitoringBot(mode=args.mode)
    await bot.init()
    print(f"🚀 [{bot.usecase.name}] 파이프라인 1회 실행...\n")
    try:
        await bot.run_pipeline()
        print("\n✅ 파이프라인 완료")
    finally:
        await bot.shutdown()


async def cmd_stats(args):
    """DB 통계 조회"""
    from src.storage.repository import Repository

    repo = Repository()
    try:
        await repo.init_db()
        stats = await repo.get_listing_stats()

        print("📊 DB 통계")
        print(f"   수집 매물: {stats['total_listings']:,}개")
        print(f"   분석 완료: {stats['scored_listings']:,}개")
        print(f"   알림 발송: {stats['notified_listings']:,}개")
        print(f"   평균 스코어: {stats['avg_deal_score']}/100")

        if args.top:
            top = await repo.get_top_deals(limit=args.top)
            if top:
                print(f"\n🏆 TOP {args.top} 딜:")
                for i, deal in enumerate(top, 1):
                    score = deal.deal_score or 0
                    discount = (
                        f"-{deal.discount_rate:.0%}" if deal.discount_rate else ""
                    )
                    print(
                        f"   {i}. [{score}점] {deal.title[:40]}"
                        f" | {deal.price:,} {discount}"
                    )
    finally:
        await repo.close()


async def cmd_modes(args):
    """사용 가능한 모드 목록"""
    from src.usecases import get_usecase

    print("📋 사용 가능한 모드:\n")
    for mode_key in AVAILABLE_MODES:
        uc = get_usecase(mode_key)
        crawlers = [c.platform for c in uc.get_crawlers()]
        print(f"  [{mode_key}] {uc.name}")
        print(f"    크롤러: {', '.join(crawlers)}")
        print(f"    기본 키워드: {', '.join(uc.default_keywords)}")
        print()


async def cmd_dashboard(args):
    """Streamlit 대시보드 실행"""
    import subprocess

    subprocess.run([
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "src/dashboard/app.py",
        "--server.port",
        str(args.port),
    ])


def parse_args():
    parser = argparse.ArgumentParser(
        description="AI 모니터링/알림 에이전트 CLI"
    )
    subparsers = parser.add_subparsers(dest="command", help="명령어")

    # modes
    subparsers.add_parser("modes", help="사용 가능한 모드 목록")

    # crawl
    p_crawl = subparsers.add_parser("crawl", help="수동 크롤링")
    p_crawl.add_argument(
        "--mode", "-m", default="used_goods", choices=AVAILABLE_MODES
    )
    p_crawl.add_argument("--platform", "-p", default="", help="특정 플랫폼만")
    p_crawl.add_argument("--keyword", "-k", required=True, help="검색 키워드")
    p_crawl.add_argument("--region", "-r", default="", help="지역")

    # analyze
    p_analyze = subparsers.add_parser("analyze", help="수동 AI 분석")
    p_analyze.add_argument(
        "--mode", "-m", default="used_goods", choices=AVAILABLE_MODES
    )
    p_analyze.add_argument("--title", "-t", required=True, help="제목")
    p_analyze.add_argument("--price", type=int, required=True, help="가격")
    p_analyze.add_argument("--description", "-d", default="", help="설명")
    p_analyze.add_argument(
        "--skip-ai", action="store_true", help="AI 분석 건너뛰기"
    )

    # pipeline
    p_pipeline = subparsers.add_parser("pipeline", help="파이프라인 1회 실행")
    p_pipeline.add_argument(
        "--mode", "-m", default="used_goods", choices=AVAILABLE_MODES
    )

    # stats
    p_stats = subparsers.add_parser("stats", help="DB 통계")
    p_stats.add_argument("--top", type=int, default=0, help="TOP N 딜 표시")

    # dashboard
    p_dash = subparsers.add_parser("dashboard", help="Streamlit 대시보드 실행")
    p_dash.add_argument("--port", type=int, default=8501)

    return parser.parse_args()


def main():
    args = parse_args()
    if not args.command:
        print("사용법: python -m src.cli <command> [옵션]")
        print("       python -m src.cli modes      — 사용 가능한 모드 보기")
        print("       python -m src.cli --help")
        return

    command_map = {
        "modes": cmd_modes,
        "crawl": cmd_crawl,
        "analyze": cmd_analyze,
        "pipeline": cmd_pipeline,
        "stats": cmd_stats,
        "dashboard": cmd_dashboard,
    }

    try:
        asyncio.run(command_map[args.command](args))
    except ConfigurationError as e:
        print(f"\n❌ 설정 오류: {e}")
        sys.exit(1)
    except BotError as e:
        print(f"\n❌ 실행 오류: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n⏹️ 중단됨")
    except Exception as e:
        print(f"\n❌ 예상치 못한 오류: {type(e).__name__}: {e}")
        logger.error("cli.error", error=str(e), error_type=type(e).__name__)
        sys.exit(1)


if __name__ == "__main__":
    main()
