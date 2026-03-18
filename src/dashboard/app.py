"""Streamlit 대시보드 — AI 모니터링 에이전트 현황"""

import asyncio

import streamlit as st

from src.config import settings
from src.storage.repository import Repository
from src.usecases import USECASE_REGISTRY, get_usecase


def run_async(coro):
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures

            with concurrent.futures.ThreadPoolExecutor() as pool:
                return pool.submit(asyncio.run, coro).result()
        return loop.run_until_complete(coro)
    except RuntimeError:
        return asyncio.run(coro)


@st.cache_resource
def get_repo():
    try:
        repo = Repository()
        run_async(repo.init_db())
        return repo
    except Exception as e:
        st.error(f"데이터베이스 연결 실패: {e}")
        return None


def main():
    st.set_page_config(
        page_title="AI 모니터링 에이전트",
        page_icon="🤖",
        layout="wide",
    )

    st.title("🤖 AI 모니터링/알림 에이전트 대시보드")

    repo = get_repo()
    if repo is None:
        st.warning("데이터베이스에 연결할 수 없습니다. 설정을 확인하세요.")
        st.stop()

    # ── 사이드바: 모드 선택 ──
    with st.sidebar:
        st.markdown("### ⚙️ 설정")

        mode_options = {k: get_usecase(k).name for k in USECASE_REGISTRY}
        selected_mode = st.selectbox(
            "모니터링 모드",
            options=list(mode_options.keys()),
            format_func=lambda x: mode_options[x],
            index=(
                list(mode_options.keys()).index(settings.bot_mode)
                if settings.bot_mode in mode_options
                else 0
            ),
        )

        usecase = get_usecase(selected_mode)
        st.caption(
            f"크롤러: {', '.join(c.platform for c in usecase.get_crawlers())}"
        )
        st.caption(f"기본 키워드: {', '.join(usecase.default_keywords)}")

        st.divider()
        st.text(f"크롤링 주기: {settings.crawl_interval_minutes}분")
        st.text(f"최소 딜 스코어: {settings.min_deal_score}")
        st.text(f"최소 할인율: {settings.min_discount_rate:.0%}")
        st.text(f"AI 모델: {settings.ai_model}")

        st.divider()
        if st.button("🔄 새로고침"):
            st.rerun()

    # ── 통계 카드 ──
    try:
        stats = run_async(repo.get_listing_stats())
    except Exception as e:
        st.error(f"통계 조회 실패: {e}")
        stats = {
            "total_listings": 0,
            "scored_listings": 0,
            "notified_listings": 0,
            "avg_deal_score": 0,
        }

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("📦 수집", f"{stats['total_listings']:,}")
    col2.metric("🔍 분석", f"{stats['scored_listings']:,}")
    col3.metric("📨 알림", f"{stats['notified_listings']:,}")
    col4.metric("⭐ 평균", f"{stats['avg_deal_score']}/100")

    st.divider()

    # ── 탭 ──
    tab1, tab2, tab3 = st.tabs(["🏆 인기 딜", "📋 전체 매물", "🔔 유저 필터"])

    with tab1:
        st.subheader(f"🏆 {usecase.name} — TOP 딜")
        try:
            top_deals = run_async(repo.get_top_deals(limit=20))
        except Exception as e:
            st.error(f"인기 딜 조회 실패: {e}")
            top_deals = []

        if not top_deals:
            st.info("아직 분석된 매물이 없습니다.")
        else:
            for deal in top_deals:
                score = deal.deal_score or 0
                discount = deal.discount_rate or 0

                if score >= 90:
                    color = "🔴"
                elif score >= 70:
                    color = "🟠"
                else:
                    color = "🟡"

                platform_names = usecase.platform_names
                platform_display = platform_names.get(
                    deal.platform, deal.platform
                )

                with st.container(border=True):
                    c1, c2, c3, c4 = st.columns([4, 2, 2, 1])
                    c1.markdown(f"**{deal.title[:50]}**")
                    c2.markdown(f"💰 **{deal.price:,}**")
                    c3.markdown(f"📉 -{discount:.0%}")
                    c4.markdown(f"{color} **{score}점**")

                    dc1, dc2, dc3 = st.columns(3)
                    dc1.caption(
                        f"📍 {deal.location or '미상'} | {platform_display}"
                    )
                    if deal.market_price_estimate:
                        dc2.caption(
                            f"시세 약 {deal.market_price_estimate:,}"
                        )
                    risk_map = {
                        "low": "🟢 낮음",
                        "medium": "🟡 보통",
                        "high": "🔴 높음",
                    }
                    dc3.caption(
                        f"리스크: {risk_map.get(deal.risk_level or '', '⚪')}"
                    )

                    if deal.tags and isinstance(deal.tags, list):
                        st.caption(
                            " ".join(f"`#{t}`" for t in deal.tags)
                        )

                    st.link_button(
                        "🔗 바로가기", deal.url, use_container_width=False
                    )

    with tab2:
        st.subheader("📋 최근 수집 매물")

        filter_col1, filter_col2 = st.columns(2)
        all_platforms = ["전체"] + [
            c.platform for c in usecase.get_crawlers()
        ]
        platform_filter = filter_col1.selectbox("플랫폼", all_platforms)
        score_filter = filter_col2.slider("최소 스코어", 0, 100, 0)

        try:
            recent = run_async(repo.get_recent_listings(limit=50))
        except Exception as e:
            st.error(f"매물 조회 실패: {e}")
            recent = []

        if platform_filter != "전체":
            recent = [r for r in recent if r.platform == platform_filter]
        if score_filter > 0:
            recent = [
                r for r in recent if (r.deal_score or 0) >= score_filter
            ]

        if not recent:
            st.info("조건에 맞는 매물이 없습니다.")
        else:
            rows = []
            for listing in recent:
                rows.append({
                    "플랫폼": listing.platform,
                    "제목": listing.title[:40],
                    "가격": f"{listing.price:,}",
                    "스코어": listing.deal_score or "-",
                    "할인율": (
                        f"-{listing.discount_rate:.0%}"
                        if listing.discount_rate
                        else "-"
                    ),
                    "리스크": listing.risk_level or "-",
                    "지역": listing.location or "-",
                    "알림": "✅" if listing.notified else "❌",
                })
            st.dataframe(rows, use_container_width=True)

    with tab3:
        st.subheader("🔔 등록된 유저 필터")
        try:
            filters = run_async(repo.get_active_filters())
        except Exception as e:
            st.error(f"필터 조회 실패: {e}")
            filters = []

        if not filters:
            st.info(
                "등록된 유저 필터가 없습니다."
                " Telegram에서 /setfilter 로 설정하세요."
            )
        else:
            for f in filters:
                with st.container(border=True):
                    fc1, fc2 = st.columns([3, 1])
                    keywords = (
                        ", ".join(f.keywords) if f.keywords else "없음"
                    )
                    fc1.markdown(
                        f"**Chat ID**: `{f.telegram_chat_id}`"
                    )
                    fc2.markdown(
                        "✅ 활성" if f.is_active else "⏸️ 비활성"
                    )

                    max_price = (
                        f"{f.max_price:,}" if f.max_price else "제한없음"
                    )
                    min_disc = (
                        f"{f.min_discount_rate:.0%}"
                        if f.min_discount_rate
                        else "제한없음"
                    )
                    st.caption(
                        f"🔑 키워드: {keywords} | "
                        f"💰 최대가격: {max_price} | "
                        f"📉 최소할인: {min_disc}"
                    )


if __name__ == "__main__":
    main()
