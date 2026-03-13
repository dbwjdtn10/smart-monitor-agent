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
[스케줄러 (매 N분)] → [크롤러 (병렬)] → [중복 필터] → [시그널 탐지 (룰 기반)]
                                                           ↓
                                                    [AI 분석 (Gemini)]
                                                           ↓
                                              [DB 저장] → [유저 필터 매칭]
                                                           ↓
                                                    [Telegram 알림]
```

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
| Dashboard | Streamlit |
| Deploy | Docker |

## 📁 프로젝트 구조

```
src/
├── main.py                  # 엔트리포인트 + 파이프라인
├── config.py                # 설정 관리 (pydantic-settings)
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
│   ├── deal_scorer.py       # Gemini 기반 가치 평가
│   ├── signal_detector.py   # 룰 기반 시그널 탐지
│   └── dedup.py             # 중복 필터링
│
├── notifiers/               # 알림 모듈
│   ├── telegram.py          # Telegram 봇
│   └── discord.py           # Discord 웹훅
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
| `/status` | 봇 통계 |

## 🧪 테스트

```bash
pip install -e ".[dev]"
pytest tests/ -v    # 57개 테스트
```

## 📄 License

MIT
