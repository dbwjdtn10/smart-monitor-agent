# AI 모니터링/알림 에이전트 봇 — CLI 바이브코딩 기획서

## 프로젝트 개요

웹 데이터를 주기적으로 크롤링하고, AI가 조건을 판단하여 Telegram/Discord로 알림을 보내는 에이전트 시스템.
첫 번째 유즈케이스: **중고거래 급매물 스나이핑 봇** (당근마켓, 번개장터, 중고나라)

---

## 기술 스택

- **언어**: Python 3.12+
- **크롤링**: Playwright (동적 렌더링), httpx (API 기반)
- **AI 판단**: Claude API (Sonnet) — 급매 시그널 분석, 가치 평가
- **DB**: SQLite (로컬 MVP) → PostgreSQL (스케일업 시)
- **알림**: Telegram Bot API (1순위), Discord Webhook (2순위)
- **스케줄러**: APScheduler (로컬) → Celery + Redis (스케일업 시)
- **대시보드**: Streamlit (MVP) → FastAPI + React (스케일업 시)
- **배포**: Docker → Railway / Fly.io / VPS

---

## 디렉토리 구조

```
smart-alert-bot/
├── pyproject.toml
├── .env.example              # API 키 템플릿
├── docker-compose.yml
├── Dockerfile
├── README.md
│
├── src/
│   ├── __init__.py
│   ├── main.py               # 엔트리포인트, 스케줄러 실행
│   ├── config.py              # 설정 관리 (pydantic-settings)
│   │
│   ├── crawlers/              # 크롤러 모듈
│   │   ├── __init__.py
│   │   ├── base.py            # BaseCrawler 추상 클래스
│   │   ├── danggeun.py        # 당근마켓 크롤러
│   │   ├── bunjang.py         # 번개장터 크롤러
│   │   └── junggo.py          # 중고나라 크롤러
│   │
│   ├── analyzers/             # AI 분석 모듈
│   │   ├── __init__.py
│   │   ├── deal_scorer.py     # 매물 가치 평가 (Claude API)
│   │   ├── signal_detector.py # 급매 시그널 탐지
│   │   └── dedup.py           # 중복 매물 필터링 (임베딩 기반)
│   │
│   ├── notifiers/             # 알림 모듈
│   │   ├── __init__.py
│   │   ├── base.py            # BaseNotifier 추상 클래스
│   │   ├── telegram.py        # Telegram 봇 알림
│   │   └── discord.py         # Discord 웹훅 알림
│   │
│   ├── storage/               # 데이터 저장
│   │   ├── __init__.py
│   │   ├── models.py          # SQLAlchemy / SQLite 모델
│   │   └── repository.py      # CRUD 레포지토리
│   │
│   └── dashboard/             # 대시보드 (Phase 2)
│       ├── __init__.py
│       └── app.py             # Streamlit 대시보드
│
├── prompts/                   # AI 프롬프트 템플릿
│   ├── deal_scoring.md        # 매물 평가 프롬프트
│   └── signal_detection.md    # 급매 시그널 탐지 프롬프트
│
└── tests/
    ├── test_crawlers.py
    ├── test_analyzers.py
    └── test_notifiers.py
```

---

## 핵심 모듈 상세

### 1. 크롤러 (crawlers/)

```
BaseCrawler (추상 클래스)
├── async fetch_listings() -> list[RawListing]    # 매물 목록 수집
├── async fetch_detail(url) -> ListingDetail       # 상세 정보 수집
└── parse_price(text) -> int                       # 가격 파싱

RawListing:
  - id: str (플랫폼 고유 ID)
  - platform: str ("danggeun" | "bunjang" | "junggo")
  - title: str
  - price: int
  - description: str
  - url: str
  - images: list[str]
  - location: str
  - posted_at: datetime
  - seller_info: dict (거래 횟수, 평점 등)
```

**크롤링 전략:**
- 당근마켓: 공식 API가 없으므로 Playwright로 동적 크롤링, 지역 설정 기반
- 번개장터: API 엔드포인트 리버스 엔지니어링 (httpx)
- 중고나라: 카페 API 활용 또는 Playwright
- Rate limiting: 플랫폼별 요청 간격 설정 (2-5초)
- User-Agent rotation, Proxy 풀 (스케일업 시)

### 2. AI 분석기 (analyzers/)

**deal_scorer.py — 매물 가치 평가:**
```
입력: RawListing (제목, 가격, 설명, 셀러 정보)
출력: DealScore
  - score: float (0-100, 높을수록 좋은 딜)
  - market_price_estimate: int (시세 추정가)
  - discount_rate: float (시세 대비 할인율)
  - risk_level: str ("low" | "medium" | "high")
  - reasoning: str (판단 근거)
  - tags: list[str] ("급매", "미개봉", "택포" 등)
```

**signal_detector.py — 급매 시그널 탐지:**
```
Claude API로 자연어 분석:
- "급처분", "네고 가능", "오늘 중 거래", "이사 정리" 등 급매 패턴
- 시세 대비 20% 이상 저렴한 가격
- 새 게시글 (30분 이내)
- 셀러의 과거 거래 이력 기반 신뢰도
```

**dedup.py — 중복 제거:**
```
- 제목 + 가격 + 이미지 해시 기반 정확 매칭
- (Phase 2) 텍스트 임베딩 기반 유사 매물 클러스터링
```

### 3. 알림 (notifiers/)

**Telegram 알림 포맷:**
```
🔥 급매 발견! [score: 92/100]

📦 [닌텐도 스위치 OLED 미개봉] 
💰 180,000원 (시세 280,000원, -35%)
📍 서울 강남구
⏰ 3분 전 등록

🏷️ #급매 #미개봉 #택포
⚠️ 리스크: 낮음

🔗 바로가기: [링크]
```

**알림 설정 (유저별):**
- 관심 키워드 (예: "맥북", "아이폰", "PS5")
- 최대 가격
- 최소 할인율
- 지역 필터
- 알림 빈도 (즉시 / 1시간 요약 / 하루 요약)

### 4. 스토리지 (storage/)

**DB 스키마:**
```
listings:
  - id (PK)
  - platform
  - platform_id
  - title
  - price
  - description
  - url
  - location
  - posted_at
  - crawled_at
  - deal_score
  - market_price_estimate
  - discount_rate
  - risk_level
  - tags (JSON)
  - notified (boolean)
  - status ("active" | "sold" | "deleted")

user_filters:
  - id (PK)
  - telegram_chat_id
  - keywords (JSON)
  - max_price
  - min_discount_rate
  - locations (JSON)
  - notify_frequency
  - is_active

notifications_log:
  - id (PK)
  - listing_id (FK)
  - user_filter_id (FK)
  - sent_at
  - channel ("telegram" | "discord")
```

---

## 실행 플로우

```
[매 5분마다 실행]
    │
    ├─ 1. 크롤러 실행 (각 플랫폼 병렬)
    │     └─ 새 매물 수집 → RawListing 리스트
    │
    ├─ 2. 중복 필터링
    │     └─ DB 조회 → 이미 수집된 매물 제외
    │
    ├─ 3. AI 분석 (배치)
    │     ├─ 급매 시그널 탐지
    │     └─ 가치 평가 (score 70+ 만 상세 분석)
    │
    ├─ 4. DB 저장
    │     └─ 분석 결과 포함하여 저장
    │
    └─ 5. 알림 발송
          └─ 유저 필터 매칭 → 조건 충족 시 알림
```

---

## 개발 단계

### Phase 1: MVP (1-2주)
- [ ] 프로젝트 세팅 (pyproject.toml, Docker, .env)
- [ ] 당근마켓 크롤러 1개 구현
- [ ] Claude API 기반 deal_scorer 구현
- [ ] SQLite 저장소 구현
- [ ] Telegram 알림 봇 구현
- [ ] APScheduler로 주기 실행
- [ ] Docker로 로컬 실행 가능하게 패키징

### Phase 2: 확장 (2-4주)
- [ ] 번개장터, 중고나라 크롤러 추가
- [ ] 임베딩 기반 중복 제거
- [ ] 유저별 필터 설정 (Telegram 명령어)
- [ ] Streamlit 대시보드
- [ ] Railway/Fly.io 배포

### Phase 3: 수익화 (4-8주)
- [ ] 유료 구독 시스템 (Toss Payments)
- [ ] 무료: 키워드 1개, 알림 하루 5개
- [ ] 프리미엄(월 9,900원): 키워드 무제한, 즉시 알림, 우선 분석
- [ ] 프로(월 29,900원): API 접근, 커스텀 필터, 리셀 분석 리포트
- [ ] 채용공고/부동산 등 유즈케이스 확장
- [ ] FastAPI + React 대시보드

---

## 환경 변수 (.env)

```
# AI
ANTHROPIC_API_KEY=sk-ant-...
AI_MODEL=claude-sonnet-4-20250514

# Telegram
TELEGRAM_BOT_TOKEN=123456:ABC-DEF...
TELEGRAM_ADMIN_CHAT_ID=123456789

# 크롤링 설정
CRAWL_INTERVAL_MINUTES=5
CRAWL_REGIONS=서울,경기       # 쉼표 구분
TARGET_KEYWORDS=맥북,아이폰,PS5,닌텐도

# DB
DATABASE_URL=sqlite:///./data/bot.db

# 스코어링
MIN_DEAL_SCORE=70             # 이 이상만 알림
MIN_DISCOUNT_RATE=0.15        # 시세 대비 15% 이상 할인만
```

---

## CLI 바이브코딩 시 Claude Code에게 줄 초기 프롬프트

```
이 프로젝트는 중고거래 급매물 스나이핑 봇이야.

기술 스택: Python 3.12, Playwright, Claude API, SQLite, Telegram Bot, APScheduler, Docker

디렉토리 구조는 이 기획서(SPEC.md)를 따라줘.

Phase 1 MVP부터 시작하자:
1. 먼저 pyproject.toml과 기본 설정부터
2. 당근마켓 크롤러 구현
3. Claude API 기반 deal_scorer 
4. SQLite 저장소
5. Telegram 알림 봇
6. main.py에서 스케줄러로 전체 파이프라인 연결
7. Docker로 패키징

각 단계마다 테스트 코드도 같이 작성해줘.
코드는 async/await 기반으로 작성하고, 타입 힌트 필수.
에러 핸들링과 로깅(structlog)도 포함해줘.
```

---

## 수익 예측

| 단계 | 기간 | 구독자 수 | 월 수익 | 비용 |
|------|------|----------|---------|------|
| MVP 베타 | 1-2주 | 0 (본인 사용) | 0원 | API ~1만원 |
| 베타 공개 | 1개월 | 50명 (무료) | 0원 | API ~3만원 |
| 유료 전환 | 2-3개월 | 무료 200 + 유료 30 | ~30만원 | API ~5만원 |
| 성장기 | 6개월 | 무료 500 + 유료 100 | ~100-200만원 | API+서버 ~15만원 |

---

## 참고: 법적 고려사항

- 크롤링: robots.txt 준수, 과도한 요청 금지, 개인정보 수집 X
- 중고거래 플랫폼 ToS 확인 필요
- 수익화 시 사업자 등록 (간이과세자 가능, 연 8,000만원 이하)
- 개인정보보호법: 유저 데이터 최소 수집, 암호화 저장
