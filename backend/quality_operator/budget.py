from __future__ import annotations

from dataclasses import dataclass

from .schemas import InvalidInput


@dataclass(frozen=True)
class BudgetPolicy:
    """Hard limits in micro-USD. Every limit is required: a missing one cannot mean 'unlimited'."""
    per_request_micro_usd: int
    per_user_daily_micro_usd: int
    per_user_monthly_micro_usd: int
    per_tenant_monthly_micro_usd: int
    system_daily_micro_usd: int
    system_monthly_micro_usd: int
    max_input_tokens: int
    max_output_tokens: int

    def __post_init__(self) -> None:
        for name, value in self.__dict__.items():
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise InvalidInput(f"budget '{name}' must be a positive integer")
        if self.per_request_micro_usd > self.per_user_daily_micro_usd:
            raise InvalidInput("the per-request cap cannot exceed the per-user daily cap")
        if self.per_user_daily_micro_usd > self.per_user_monthly_micro_usd:
            raise InvalidInput("the per-user daily cap cannot exceed the per-user monthly cap")
        if self.system_daily_micro_usd > self.system_monthly_micro_usd:
            raise InvalidInput("the system daily cap cannot exceed the system monthly cap")
