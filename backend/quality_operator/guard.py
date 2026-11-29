"""The spend guard: every AI call goes through reserve -> call -> settle. Fail closed at every step."""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Protocol, Sequence

from .budget import BudgetPolicy
from .ledger import Ledger
from .pricing import PriceBook
from .schemas import (BudgetExceeded, ControlUnavailable, Disabled, InvalidInput, Provenance, RetentionClass,
                      RightsRefused, Scope, TokenUsage, UsageEvent)


@dataclass(frozen=True)
class ProviderRequest:
    prompt: str
    max_output_tokens: int
    model: str


@dataclass(frozen=True)
class ProviderResult:
    text: str
    usage: TokenUsage | None  # None when the provider reports no usage; Siamsil then estimates
    model_version: str


class Provider(Protocol):
    """Provider-independent contract. Tests use mocks; no real adapter exists in this milestone."""
    name: str

    def complete(self, request: ProviderRequest) -> ProviderResult: ...


@dataclass(frozen=True)
class CallSpec:
    scope: Scope
    model: str
    prompt: str
    purpose: str
    prompt_revision: str
    terms_review_ref: str
    max_output_tokens: int
    source_ids: tuple[str, ...] = ()  # corpus or customer sources whose text is in the prompt
    retention_class: RetentionClass = RetentionClass.AUDIT
    delete_after: str | None = None


@dataclass(frozen=True)
class GuardedResult:
    text: str
    cost_micro_usd: int
    usage: TokenUsage
    provenance: Provenance
    call_id: str


def estimate_tokens(text: str) -> int:
    """A deterministic, provider-independent upper-ish estimate: one token per three UTF-8 bytes, rounded up."""
    return -(-len(text.encode("utf-8")) // 3)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def external_llm_rights_check(sources: dict) -> Callable[[Sequence[str]], None]:
    """Default-deny check against data/rights.json: every source in the prompt must be cleared for `external_llm`."""
    from services import rights_policy

    def check(source_ids: Sequence[str]) -> None:
        for source_id in source_ids:
            decision = rights_policy.authorize(sources, source_id, "external_llm")
            if not decision.allowed:
                raise RightsRefused(f"source '{source_id}' is not cleared for external_llm ({decision.reason or decision.status})")
    return check


class SpendGuard:
    def __init__(self, *, enabled: bool, ledger: Ledger, prices: PriceBook, policy: BudgetPolicy,
                 rights_check: Callable[[Sequence[str]], None], now: Callable[[], datetime] | None = None) -> None:
        self._enabled, self._ledger, self._prices, self._policy = enabled, ledger, prices, policy
        self._rights_check = rights_check
        self._now = now or (lambda: datetime.now(timezone.utc))

    def call(self, provider: Provider, spec: CallSpec) -> GuardedResult:
        if not self._enabled:
            raise Disabled("the Quality Operator is disabled (SIAMSIL_QUALITY_OPERATOR_ENABLED=false)")
        if not spec.prompt.strip() or not spec.purpose.strip():
            raise InvalidInput("a call needs a prompt and a purpose")
        if not 0 < spec.max_output_tokens <= self._policy.max_output_tokens:
            raise InvalidInput(f"max_output_tokens must be between 1 and {self._policy.max_output_tokens}")
        estimated_in = estimate_tokens(spec.prompt)
        if estimated_in > self._policy.max_input_tokens:
            raise InvalidInput(f"the prompt exceeds {self._policy.max_input_tokens} input tokens")

        now = self._now()
        stamp = now.isoformat()
        day, month = stamp[:10], stamp[:7]
        call_id = uuid.uuid4().hex
        base = dict(call_id=call_id, tenant_id=spec.scope.tenant_id, user_id=spec.scope.user_id,
                    provider=provider.name, model=spec.model, at=stamp)
        try:
            self._rights_check(spec.source_ids)
            worst = self._prices.cost(provider.name, spec.model, TokenUsage(estimated_in, spec.max_output_tokens, True))
            self._ledger.reserve(UsageEvent(kind="reserved", amount_micro_usd=worst, input_tokens=estimated_in,
                                            output_tokens=spec.max_output_tokens, estimated=True, **base),
                                 self._policy, day, month)
        except (BudgetExceeded, ControlUnavailable, RightsRefused) as refusal:
            self._record_refusal(base, type(refusal).__name__)
            raise

        try:
            result = provider.complete(ProviderRequest(spec.prompt, spec.max_output_tokens, spec.model))
        except Exception:
            # Assume the input was billed and nothing else; reconcile with the provider's report (SI-ECO-001).
            billed = self._prices.cost(provider.name, spec.model, TokenUsage(estimated_in, 0, True))
            self._ledger.append(UsageEvent(kind="settled", amount_micro_usd=billed, input_tokens=estimated_in,
                                           estimated=True, outcome="provider_error", **{**base, "at": self._now().isoformat()}))
            raise

        usage = result.usage or TokenUsage(estimated_in, estimate_tokens(result.text), True)
        cost = self._prices.cost(provider.name, spec.model, usage)
        self._ledger.append(UsageEvent(
            kind="settled", amount_micro_usd=cost, input_tokens=usage.input_tokens, output_tokens=usage.output_tokens,
            estimated=usage.estimated, outcome="overrun" if cost > worst else "ok",
            **{**base, "at": self._now().isoformat()}))
        provenance = Provenance(
            provider=provider.name, model=spec.model, model_version=result.model_version,
            prompt_revision=spec.prompt_revision, input_hash=sha256_text(spec.prompt),
            output_hash=sha256_text(result.text), purpose=spec.purpose, terms_review_ref=spec.terms_review_ref,
            retention_class=spec.retention_class, delete_after=spec.delete_after)
        return GuardedResult(result.text, cost, usage, provenance, call_id)

    def _record_refusal(self, base: dict, reason: str) -> None:
        try:
            self._ledger.append(UsageEvent(kind="refused", amount_micro_usd=0, outcome=reason, **base))
        except ControlUnavailable:
            pass  # the refusal itself still stands; only the audit line could not be written
