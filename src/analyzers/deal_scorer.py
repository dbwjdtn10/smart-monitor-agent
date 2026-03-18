import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path

import structlog
from google import genai

from src.config import settings
from src.crawlers.base import RawListing
from src.exceptions import AIQuotaExceededError, AIResponseParseError, AnalyzerError
from src.utils.retry import async_retry

logger = structlog.get_logger()

# JSON 출력 포맷 (프롬프트 끝에 공통 부착)
_JSON_SCHEMA = (
    '반드시 아래 JSON만 출력하세요:\n'
    '{{"score": 0, "market_price_estimate": 0, "discount_rate": 0.0, '
    '"risk_level": "low", "reasoning": "", "tags": []}}'
)

# 프롬프트 공통 매물 정보 블록
_LISTING_BLOCK = """\

## 매물 정보
- 제목: {title}
- 가격: {price:,}원
- 설명: {description}
- 플랫폼: {platform}
- 지역: {location}
- 판매자 정보: {seller_info}

"""


@dataclass
class DealScore:
    score: int = 0
    market_price_estimate: int = 0
    discount_rate: float = 0.0
    risk_level: str = "medium"
    reasoning: str = ""
    tags: list[str] = field(default_factory=list)


class DealScorer:
    """Gemini API 기반 매물 가치 평가 (무료 tier)"""

    _prompt_cache: dict[str, str] = {}

    def __init__(self, mode: str | None = None):
        self.client = genai.Client(api_key=settings.gemini_api_key)
        self.model = settings.ai_model
        self.mode = mode or settings.bot_mode

    def _load_prompt(self, mode: str) -> str:
        """프롬프트를 외부 파일에서 로드 (캐시). 파일 없으면 내장 폴백 사용."""
        if mode in self._prompt_cache:
            return self._prompt_cache[mode]

        prompt_file = Path(settings.prompts_dir) / f"{mode}.md"
        if prompt_file.exists():
            template = prompt_file.read_text(encoding="utf-8")
            logger.info("deal_scorer.prompt_loaded", file=str(prompt_file))
        else:
            template = _FALLBACK_PROMPTS.get(mode, _FALLBACK_PROMPTS["used_goods"])
            logger.debug("deal_scorer.prompt_fallback", mode=mode)

        full_prompt = template + _LISTING_BLOCK + _JSON_SCHEMA
        self._prompt_cache[mode] = full_prompt
        return full_prompt

    @async_retry(
        max_retries=3,
        base_delay=2.0,
        retryable_exceptions=(AIQuotaExceededError, ConnectionError, TimeoutError),
    )
    async def score(self, listing: RawListing) -> DealScore:
        """매물 가치 평가 (재시도 포함)"""
        prompt_template = self._load_prompt(self.mode)
        prompt = prompt_template.format(
            title=listing.title,
            price=listing.price,
            description=listing.description or "(설명 없음)",
            platform=listing.platform,
            location=listing.location or "(지역 미상)",
            seller_info=json.dumps(listing.seller_info, ensure_ascii=False) or "(정보 없음)",
        )

        try:
            logger.info("deal_scorer.analyze", title=listing.title, price=listing.price)

            response = await asyncio.to_thread(
                self.client.models.generate_content,
                model=self.model,
                contents=prompt,
            )

            result_text = response.text.strip()

            # JSON 파싱 (코드블록 제거)
            if "```" in result_text:
                result_text = result_text.split("```")[1]
                if result_text.startswith("json"):
                    result_text = result_text[4:]
                result_text = result_text.strip()

            data = json.loads(result_text)

            return DealScore(
                score=int(data.get("score", 0)),
                market_price_estimate=int(data.get("market_price_estimate", 0)),
                discount_rate=float(data.get("discount_rate", 0.0)),
                risk_level=data.get("risk_level", "medium"),
                reasoning=data.get("reasoning", ""),
                tags=data.get("tags", []),
            )

        except json.JSONDecodeError as e:
            logger.error("deal_scorer.json_error", error=str(e), raw=result_text[:200])
            raise AIResponseParseError(f"JSON 파싱 실패: {e}") from e
        except Exception as e:
            error_msg = str(e).lower()
            if "quota" in error_msg or "rate" in error_msg or "429" in error_msg:
                raise AIQuotaExceededError(f"API 할당량 초과: {e}") from e
            raise AnalyzerError(f"분석 실패: {e}") from e

    async def score_safe(self, listing: RawListing) -> DealScore:
        """재시도 실패 시에도 기본값 반환 (파이프라인용)"""
        try:
            return await self.score(listing)
        except Exception as e:
            logger.error("deal_scorer.fallback", error=str(e), title=listing.title[:30])
            return DealScore(reasoning=f"분석 실패: {e}")

    async def score_batch(self, listings: list[RawListing]) -> list[DealScore]:
        """여러 매물 배치 평가 (Gemini 무료 tier: 분당 15 요청)"""
        semaphore = asyncio.Semaphore(5)

        async def _score_with_limit(listing: RawListing) -> DealScore:
            async with semaphore:
                result = await self.score_safe(listing)
                await asyncio.sleep(1)  # rate limit 방지
                return result

        return await asyncio.gather(*[_score_with_limit(item) for item in listings])


# 외부 파일 없을 때 사용하는 내장 폴백 프롬프트 (역할 + 평가 기준만, 매물정보/JSON은 자동 부착)
_FALLBACK_PROMPTS: dict[str, str] = {
    "used_goods": """\
당신은 중고거래 매물 가치 평가 전문가입니다.
아래 매물 정보를 분석하여 JSON 형식으로 평가 결과를 반환하세요.

## 평가 기준
1. 시세 추정: 해당 제품의 현재 중고 시세를 추정
2. 할인율 계산: (시세 - 판매가) / 시세
3. 급매 시그널: 급처분, 네고 가능, 오늘 중 거래 등
4. 리스크 평가: 사기 가능성, 제품 상태 불확실성
5. 종합 점수: 0-100점
""",
    "job_posting": """\
당신은 채용공고 분석 전문가입니다.
아래 채용공고를 분석하여 JSON 형식으로 평가 결과를 반환하세요.

## 평가 기준
1. 시장 급여 추정: 해당 포지션의 시장 평균 연봉
2. 급여 경쟁력: (제시 급여 - 시장 평균) / 시장 평균
3. 긴급 채용 시그널: 급구, 즉시 입사, 우대조건 등
4. 리스크 평가: 회사 안정성, 업무 강도 등
5. 종합 점수: 0-100점
""",
    "price_tracker": """\
당신은 해외직구 가격 분석 전문가입니다.
아래 상품 정보를 분석하여 JSON 형식으로 평가 결과를 반환하세요.

## 평가 기준
1. 국내 시세 추정: 해당 제품의 국내 판매가
2. 절약율: (국내가 - 해외직구가) / 국내가
3. 특가 시그널: 할인, 쿠폰, 한정 수량 등
4. 리스크 평가: 배송 기간, 관세, A/S 등
5. 종합 점수: 0-100점
""",
}
