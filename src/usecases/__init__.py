from src.usecases.base import BaseUseCase
from src.usecases.job_posting import JobPostingUseCase
from src.usecases.price_tracker import PriceTrackerUseCase
from src.usecases.used_goods import UsedGoodsUseCase

USECASE_REGISTRY: dict[str, type[BaseUseCase]] = {
    "used_goods": UsedGoodsUseCase,
    "job_posting": JobPostingUseCase,
    "price_tracker": PriceTrackerUseCase,
}


def get_usecase(mode: str) -> BaseUseCase:
    """모드에 따른 유즈케이스 인스턴스 반환"""
    usecase_cls = USECASE_REGISTRY.get(mode)
    if not usecase_cls:
        raise ValueError(
            f"지원하지 않는 모드: {mode}. "
            f"사용 가능: {', '.join(USECASE_REGISTRY.keys())}"
        )
    return usecase_cls()


__all__ = [
    "BaseUseCase",
    "UsedGoodsUseCase",
    "JobPostingUseCase",
    "PriceTrackerUseCase",
    "USECASE_REGISTRY",
    "get_usecase",
]
