# Smart Monitor Agent — 포트폴리오 브리핑

> 이 문서는 면접/포트폴리오 발표 전에 반드시 읽어야 할 핵심 내용을 정리한 것입니다.

---

## 1. 프로젝트 한 줄 소개

**"AI 에이전트 기반 멀티 플랫폼 모니터링 봇"** — 7개 플랫폼에서 데이터를 병렬 크롤링하고, Gemini AI가 가치를 판단하여, 조건에 맞는 유저에게 Telegram으로 실시간 알림을 보내는 플러그인 아키텍처 시스템

---

## 2. 면접에서 어필할 핵심 포인트

### 아키텍처 설계 역량
- **Strategy 패턴** 기반 플러그인 시스템: `BaseUseCase`를 상속하면 크롤러/시그널/알림 포맷을 교체할 수 있음
- `.env`의 `BOT_MODE` 하나로 `used_goods` → `job_posting` → `price_tracker` 전환
- **새 유즈케이스 추가 시 기존 코드 변경 0줄** (Open/Closed Principle)

### 에러 복구 전략 (면접 단골 질문)
- **예외 계층**: `BotError` → `CrawlerError` / `AnalyzerError` / `NotifierError`로 분류
- **차등 복구**: 타임아웃 → 재시도, 차단(403) → 스킵, API 할당량 → 백오프
- **Exponential Backoff**: `@async_retry` 데코레이터로 jitter 포함 지수 백오프 적용
- **Graceful Degradation**: 크롤러 일부 실패해도 나머지 결과는 정상 처리

### 운영 가시성 (Observability)
- **Health Check**: 연속 실패 2회 → DEGRADED, 5회 → UNHEALTHY 자동 전환
- **파이프라인 메트릭**: 실행 횟수, 성공률, 크롤링/알림 누적, 실행 시간
- **프로덕션 로깅**: JSON/콘솔 분기, 10MB 로테이션, 에러 전용 로그 분리

### 테스트 전략
- **115개 테스트** / 12개 파일
- **유닛**: 시그널 탐지, 중복 필터, 설정 검증, 예외 계층, 재시도, 헬스체크
- **통합**: 파이프라인 전체 흐름 모킹 (빈 결과, 중복, 성공, 에러, 부분 실패)
- **CLI**: 인자 파싱, 명령 실행, 에러 핸들링

---

## 3. 기술 스택별 알아야 할 것

### Python 3.12 async/await
- `asyncio.gather(*tasks, return_exceptions=True)` — 병렬 크롤링에서 일부 실패를 허용
- `asyncio.Semaphore(5)` — Gemini API 동시 요청 제한
- `asyncio.to_thread()` — 동기 Gemini SDK를 비동기로 래핑
- **질문 대비**: "왜 멀티스레딩이 아니라 async/await를 썼나요?"
  - → I/O 바운드 작업 (네트워크 요청) 위주이므로 async가 적합. GIL 영향 없음.

### Playwright 크롤링
- 동적 렌더링이 필요한 5개 플랫폼 (당근, 중고나라, 사람인, Amazon, AliExpress)
- `wait_until="networkidle"` — SPA 완전 로딩 후 파싱
- `query_selector_all` — CSS 셀렉터 기반 DOM 파싱
- **질문 대비**: "봇 차단은 어떻게 대응하나요?"
  - → `CrawlerBlockedError` 예외 분리, User-Agent 설정, 요청 간 딜레이, 캡차/403 감지

### httpx API 크롤링
- 번개장터, 원티드는 API 엔드포인트 직접 호출
- `httpx.AsyncClient` — 비동기 HTTP, 타임아웃, 헤더 관리
- **질문 대비**: "API vs Playwright 선택 기준은?"
  - → API가 있으면 API (안정적, 빠름), 없으면 Playwright (동적 렌더링 필수)

### Google Gemini API
- `google-genai` SDK로 프롬프트 → JSON 응답
- 무료 tier: 분당 15 요청 → Semaphore(5) + 1초 sleep으로 제어
- JSON 코드블록 제거 로직 (AI가 ```json으로 감쌀 때 대응)
- **질문 대비**: "AI 응답이 이상하면?"
  - → `AIResponseParseError` 예외, `score_safe()` 폴백, 재시도 3회

### SQLAlchemy 2.0 + aiosqlite
- `async_sessionmaker` — 비동기 세션 팩토리
- `Mapped[]` 타입 힌트 — 선언적 매핑
- **질문 대비**: "왜 SQLite? PostgreSQL은?"
  - → MVP 단계에서 SQLite로 빠른 개발, config에서 `DATABASE_URL` 변경만으로 PostgreSQL 전환 가능

### structlog
- 구조화된 로깅 — key=value 형태로 검색/필터 용이
- `structlog.contextvars` — 요청 간 컨텍스트 공유
- **질문 대비**: "왜 print가 아니라 structlog?"
  - → 프로덕션에서 JSON 파싱 가능, 로그 레벨 제어, 파일 로테이션

### pydantic-settings
- `.env` → Python 타입 자동 변환
- `validate_for_run()` — 실행 전 필수 설정 검증 (Fail-fast)

---

## 4. 코드 흐름 (면접 화이트보드용)

```
1. main() 시작
   → settings.validate_or_raise()   # 설정 검증
   → MonitoringBot() 생성            # 유즈케이스 플러그인 로드
   → bot.init()                      # DB 초기화 + 기존 ID 로드

2. run_pipeline() (매 N분 실행)
   → 크롤러 7개 병렬 실행            # asyncio.gather, return_exceptions=True
   → 중복 필터링                     # ID + 콘텐츠 해시 기반
   → 시그널 탐지                     # 룰 기반 패턴 매칭 (urgent + positive)
   → AI 분석                         # Gemini API, Semaphore(5), Retry(3x)
   → DB 저장                         # SQLAlchemy async
   → 알림 발송                       # Admin + 유저 필터 매칭
   → 메트릭 기록                     # HealthCheck.record_success/failure

3. Telegram 폴링
   → /setfilter, /status, /health 등 명령 처리
   → 유저별 키워드/가격/지역 필터 관리
```

---

## 5. 프로젝트 수치

| 항목 | 수치 |
|------|------|
| 소스 코드 | ~2,400 라인 / 22 모듈 |
| 테스트 | 115개 / 12 파일 |
| 크롤러 | 7개 플랫폼 (Playwright 5 + httpx 2) |
| 유즈케이스 | 3개 모드 (중고거래, 채용, 해외직구) |
| CI/CD | GitHub Actions 3단계 (lint → test → docker) |
| 린트 | ruff 0 에러 |

---

## 6. 질문 예상 & 답변 가이드

### "이 프로젝트에서 가장 어려웠던 점은?"
→ **크롤러 안정성**. 사이트마다 DOM 구조가 달라서 fallback 셀렉터가 필요했고, 차단/타임아웃을 예외 계층으로 분류해서 각각 다른 복구 전략을 적용했다.

### "확장성은 어떻게 보장하나요?"
→ **Strategy 패턴**. `BaseUseCase`를 상속하고 `USECASE_REGISTRY`에 등록하면 새 모니터링 대상을 추가할 수 있다. 크롤러도 `BaseCrawler`를 상속하면 된다. 설정은 모두 환경변수로 관리되어 코드 변경 없이 동작을 바꿀 수 있다.

### "실제 서비스로 올린다면 뭘 바꿔야 하나요?"
→ 3가지: (1) SQLite → PostgreSQL (DATABASE_URL만 변경), (2) Redis 캐시로 dedup 고도화, (3) Kubernetes + 크롤러별 워커 분리

### "테스트 전략은?"
→ **피라미드 구조**: 유닛 테스트로 개별 컴포넌트 검증, 통합 테스트로 파이프라인 전체 흐름을 모킹으로 검증. 외부 의존성(Gemini API, Telegram, Playwright)은 모킹해서 CI에서 안정적으로 돌아간다.

### "왜 Gemini API를 선택했나요?"
→ **무료 tier**가 있어서 개인 프로젝트에 적합. `config.py`의 `AI_MODEL`만 바꾸면 다른 모델로 교체 가능하고, 프롬프트는 `prompts/` 디렉토리에 외부화되어 있어서 코드 변경 없이 프롬프트 튜닝이 가능하다.

---

## 7. 포트폴리오 발표 시 데모 순서 추천

1. **README 소개** — 아키텍처 다이어그램, 디자인 패턴 테이블 보여주기
2. **CLI 데모** — `python -m src.cli modes` → `crawl` → `stats`
3. **코드 워크스루** — `usecases/base.py` (Strategy 패턴) → `utils/retry.py` (데코레이터) → `health.py` (메트릭)
4. **테스트 실행** — `pytest tests/ -v --cov=src` 결과 보여주기
5. **CI/CD** — GitHub Actions 워크플로우 설명

---

## 8. 주의할 점

- **크롤러는 실제 사이트 호출하므로** 데모 시 네트워크 필요. 오프라인이면 CLI의 `--skip-ai` 옵션 활용
- **Gemini API 키가 없으면** `score_safe()`가 폴백 동작. 테스트는 모킹이라 키 없어도 통과
- **Playwright 브라우저 설치 필요**: `playwright install chromium`
- **Windows에서 개발됨**: Unix 시그널 핸들링은 `sys.platform != "win32"` 분기 있음
