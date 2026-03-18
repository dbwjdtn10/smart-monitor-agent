# 🤖 Smart Monitor Agent

**AI 에이전트 기반 리서치/모니터링 봇** — 웹 데이터를 주기적으로 크롤링하고, AI가 조건을 판단하여 Telegram으로 알림을 보내는 플러그인 아키텍처 시스템

## 📌 주요 기능

- **멀티 유즈케이스 플러그인 아키텍처** — `.env` 설정 하나로 모니터링 대상 전환
- **AI 분석** — Gemini API 기반 시세 추정, 리스크 평가, 자연어 맥락 분석
- **실시간 알림** — Telegram 봇으로 조건 매칭 시 즉시 알림
- **유저별 필터** — Telegram 명령어로 개인별 알림 조건 설정
- **대시보드** — Streamlit 기반 모니터링 현황 시각화

## 🔌 지원 모드

| 모드 | 설명 | 크롤러 |
|------|------|--------|
| `used_goods` | 중고거래 급매물 스나이핑 | 당근마켓, 번개장터, 중고나라 |
| `job_posting` | 채용공고 모니터링 | 원티드, 사람인 |
| `price_tracker` | 해외직구 가격 추적 | Amazon, AliExpress |

## 🏗️ 아키텍처

```
                         ┌────────────────────────────────────────┐
                         │          Startup Validation            │
                         │  (config 검증 → fail-fast 종료)         │
                         └──────────────┬─────────────────────────┘
                                        ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│  스케줄러     │───▶│  크롤러 (7개) │───▶│  중복 필터    │───▶│ 시그널 탐지   │
│  APScheduler │    │  Playwright  │    │  ID + Hash   │    │  룰 기반     │
│  (매 N분)    │    │  + httpx     │    │  DedupFilter │    │  패턴 매칭    │
└──────────────┘    └──────────────┘    └──────────────┘    └──────┬───────┘
                           │                                       │
                    ┌──────┘──────────────────────────────┐        ▼
                    │  에러 복구 계층                       │  ┌──────────────┐
                    │  • CrawlerTimeoutError → 재시도      │  │  AI 분석      │
                    │  • CrawlerBlockedError → 스킵        │  │  Gemini API   │
                    │  • AIQuotaExceededError → 백오프     │  │  + Retry(3x)  │
                    └─────────────────────────────────────┘  └──────┬───────┘
                                                                    │
       ┌─────────────────────────┬──────────────────────────────────┘
       ▼                         ▼                         ▼
┌──────────────┐    ┌──────────────┐    ┌──────────────────────────┐
│  DB 저장      │    │ 유저 필터 매칭 │    │  Telegram 알림            │
│  SQLAlchemy  │    │  키워드/가격   │    │  Admin + 매칭 유저         │
│  + SQLite    │    │  /지역/할인율  │    │  + Retry(2x, backoff)    │
└──────────────┘    └──────────────┘    └──────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────┐
│  Health Check & Metrics                                          │
│  • 파이프라인 성공률 추적 • 연속 실패 → DEGRADED/UNHEALTHY       │
│  • /health 명령으로 실시간 확인 • 종료 시 최종 리포트             │
└──────────────────────────────────────────────────────────────────┘
```

### 적용 디자인 패턴

| 패턴 | 적용 위치 | 설명 |
|------|----------|------|
| **Strategy** | `usecases/` | 모드별 크롤러/시그널/포맷을 교체 가능한 플러그인 |
| **Repository** | `storage/repository.py` | DB 접근 로직을 비즈니스 로직과 분리 |
| **Template Method** | `BaseCrawler`, `BaseNotifier` | 공통 인터페이스 + 플랫폼별 구현 |
| **Decorator** | `@async_retry` | 횡단 관심사(재시도)를 투명하게 적용 |
| **Observer** | Health Check | 파이프라인 이벤트를 메트릭으로 수집 |

### Strategy 패턴 기반 플러그인 시스템

```python
# 새 유즈케이스 추가: BaseUseCase 상속 → 레지스트리 등록
class MyUseCase(BaseUseCase):
    def get_crawlers(self) -> list[BaseCrawler]: ...
    def get_signal_patterns(self) -> dict: ...
    def format_alert(self, listing, score) -> str: ...
```

## 🛠️ 기술 스택

| 구분 | 기술 |
|------|------|
| Language | Python 3.12+ (async/await) |
| AI | Google Gemini API (무료 tier) |
| Crawling | Playwright (동적), httpx (API) |
| DB | SQLAlchemy + SQLite (async) |
| Notification | Telegram Bot API |
| Scheduler | APScheduler |
| Logging | structlog (JSON/콘솔, 파일 로테이션) |
| Dashboard | Streamlit |
| CI/CD | GitHub Actions (lint + test + docker) |
| Deploy | Docker |

## 📁 프로젝트 구조

```
src/
├── main.py                  # 엔트리포인트 + 파이프라인
├── config.py                # 설정 관리 (pydantic-settings) + 시작 검증
├── exceptions.py            # 커스텀 예외 계층
├── health.py                # 헬스체크 + 파이프라인 메트릭
├── logging_config.py        # 프로덕션 로깅 (JSON/콘솔, 파일 로테이션)
├── cli.py                   # CLI 도구
├── telegram_commands.py     # Telegram 명령어 핸들러
│
├── usecases/                # 유즈케이스 플러그인
│   ├── base.py              # BaseUseCase 추상 클래스
│   ├── used_goods.py        # 중고거래
│   ├── job_posting.py       # 채용공고
│   └── price_tracker.py     # 해외직구
│
├── crawlers/                # 크롤러 모듈 (7개 플랫폼)
│   ├── base.py              # BaseCrawler + RawListing
│   ├── danggeun.py          # 당근마켓 (Playwright)
│   ├── bunjang.py           # 번개장터 (httpx API)
│   ├── junggo.py            # 중고나라 (Playwright)
│   ├── wanted.py            # 원티드 (httpx API)
│   ├── saramin.py           # 사람인 (Playwright)
│   ├── amazon.py            # Amazon (Playwright)
│   └── aliexpress.py        # AliExpress (Playwright)
│
├── analyzers/               # AI 분석 모듈
│   ├── deal_scorer.py       # Gemini 기반 가치 평가 + 재시도
│   ├── signal_detector.py   # 룰 기반 시그널 탐지
│   └── dedup.py             # 중복 필터링
│
├── notifiers/               # 알림 모듈
│   ├── telegram.py          # Telegram 봇 + 재시도
│   └── discord.py           # Discord 웹훅
│
├── utils/                   # 유틸리티
│   └── retry.py             # Exponential backoff 데코레이터
│
├── storage/                 # 데이터 저장
│   ├── models.py            # SQLAlchemy 모델
│   └── repository.py        # 비동기 CRUD
│
└── dashboard/
    └── app.py               # Streamlit 대시보드
```

## 🚀 실행 방법

### 1. 환경 설정

```bash
cp .env.example .env
# .env 파일에 API 키 입력
```

| 변수 | 발급처 | 비용 |
|------|--------|------|
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/apikey) | 무료 |
| `TELEGRAM_BOT_TOKEN` | Telegram @BotFather | 무료 |
| `TELEGRAM_ADMIN_CHAT_ID` | Telegram @userinfobot | 무료 |

### 2. 설치 & 실행

```bash
pip install -e .
playwright install chromium

# 봇 실행
python -m src.main

# 또는 Docker
docker-compose up --build
```

### 3. CLI

```bash
python -m src.cli modes                              # 사용 가능한 모드
python -m src.cli crawl -m used_goods -k 맥북         # 크롤링 테스트
python -m src.cli analyze -m job_posting -t "[토스] 백엔드" --price 8000
python -m src.cli stats --top 5                       # DB 통계
python -m src.cli dashboard                           # 대시보드
```

### 4. Telegram 명령어

| 명령어 | 기능 |
|--------|------|
| `/start` | 봇 시작 |
| `/setfilter` | 알림 필터 설정 (키워드, 가격, 지역) |
| `/myfilter` | 현재 필터 확인 |
| `/enable` / `/disable` | 알림 켜기/끄기 |
| `/top` | 인기 딜 TOP 5 |
| `/status` | 봇 통계 + 파이프라인 메트릭 |
| `/health` | 시스템 헬스체크 |

## 🏗️ 엔지니어링 하이라이트

- **커스텀 예외 계층** — `BotError` → `CrawlerError`/`AnalyzerError`/`NotifierError` 분기로 에러 복구 전략 차등 적용
- **Exponential Backoff 재시도** — API 호출, Telegram 발송에 jitter 포함 지수 백오프 적용
- **Health Check + 메트릭** — 파이프라인 성공률, 연속 실패 추적, HEALTHY/DEGRADED/UNHEALTHY 자동 전환
- **Startup Validation** — 실행 전 필수 설정 6개 항목 사전 검증 (Fail-fast)
- **프로덕션 로깅** — JSON/콘솔 포맷 환경별 분기, 10MB 로테이션, 에러 전용 로그 분리
- **외부 프롬프트 관리** — `prompts/` 디렉토리에서 AI 프롬프트 로딩 (코드 변경 없이 프롬프트 교체 가능)
- **CI/CD** — GitHub Actions로 ruff 린팅 + pytest 커버리지 + Docker 빌드 자동화
- **설정 중앙화** — 타임아웃, 딜레이, 최대 건수 등 하드코딩 제거 → 환경변수 관리

## 🧪 테스트

```bash
pip install -e ".[dev]"
pytest tests/ -v              # 전체 테스트
pytest tests/ -v --cov=src    # 커버리지 포함
```

| 테스트 모듈 | 내용 |
|-------------|------|
| `test_pipeline.py` | 파이프라인 통합 테스트 (모킹) |
| `test_health.py` | 헬스체크 + 메트릭 |
| `test_retry.py` | Exponential backoff 재시도 |
| `test_exceptions.py` | 예외 계층 상속 관계 |
| `test_config.py` | 설정 검증 |
| `test_analyzers.py` | 시그널 탐지 + 중복 필터링 |
| `test_storage.py` | 저장소 CRUD + 필터 매칭 |
| `test_usecases.py` | 유즈케이스 패턴 |
| `test_crawlers.py` | 크롤러 베이스 클래스 |
| `test_notifiers.py` | 알림 메시지 포맷 |
| `test_telegram_commands.py` | Telegram 커맨드 |

## 📄 License

MIT
