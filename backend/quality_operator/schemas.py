"""Typed schemas. Raw prompts and outputs are never stored: only hashes, token counts and costs."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum

SHA256 = re.compile(r"^[0-9a-f]{64}$")
MICRO = 1_000_000


class QualityOperatorError(Exception):
    """Base class. Every refusal is an exception so a caller cannot ignore it."""


class Disabled(QualityOperatorError):
    pass


class InvalidInput(QualityOperatorError):
    pass


class RightsRefused(QualityOperatorError):
    pass


class BudgetExceeded(QualityOperatorError):
    def __init__(self, scope: str, limit: int, would_be: int) -> None:
        super().__init__(f"{scope} limit reached (limit {limit}, would be {would_be} micro-USD)")
        self.scope, self.limit, self.would_be = scope, limit, would_be


class ControlUnavailable(QualityOperatorError):
    """A cost control could not be evaluated (no price, unreadable ledger). The call is refused, never allowed."""


class KnowledgeClass(str, Enum):
    """docs/intelligence/07 section 4. Provider output is class C and never enters the verified repository on its own."""
    THIRD_PARTY_AI = "C_third_party_ai"
    PRIVATE_CUSTOMER = "D_private_customer"


class RetentionClass(str, Enum):
    NONE = "none"          # not stored beyond the call
    SHORT = "short"        # delete_after is required
    AUDIT = "audit"        # metering and hashes only


@dataclass(frozen=True)
class Scope:
    """Who a call belongs to. Every stored record and every read is bound to one tenant."""
    tenant_id: str
    user_id: str

    def __post_init__(self) -> None:
        for name in ("tenant_id", "user_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip() or len(value) > 128:
                raise InvalidInput(f"{name} must be a non-empty string of at most 128 characters")


@dataclass(frozen=True)
class PriceCard:
    """A provider's published price at a date. Supplied by configuration; nothing here ships a real price."""
    provider: str
    model: str
    input_micro_usd_per_million_tokens: int
    output_micro_usd_per_million_tokens: int
    effective_date: str
    source_ref: str  # where the price was read (a dated record under SI-PRV-001)

    def __post_init__(self) -> None:
        if min(self.input_micro_usd_per_million_tokens, self.output_micro_usd_per_million_tokens) < 0:
            raise InvalidInput("prices cannot be negative")
        if not (self.provider and self.model and self.effective_date and self.source_ref):
            raise InvalidInput("a price card needs provider, model, effective_date and source_ref")


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    output_tokens: int
    estimated: bool = False  # True when the provider did not report usage and Siamsil estimated it

    def __post_init__(self) -> None:
        if self.input_tokens < 0 or self.output_tokens < 0:
            raise InvalidInput("token counts cannot be negative")


@dataclass(frozen=True)
class Provenance:
    """SI-GOV-001: where an AI output came from and what may be done with it."""
    provider: str
    model: str
    model_version: str
    prompt_revision: str
    input_hash: str
    output_hash: str
    purpose: str
    terms_review_ref: str
    retention_class: RetentionClass
    delete_after: str | None
    knowledge_class: KnowledgeClass = KnowledgeClass.THIRD_PARTY_AI
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def __post_init__(self) -> None:
        for name in ("provider", "model", "model_version", "prompt_revision", "purpose", "terms_review_ref"):
            if not str(getattr(self, name)).strip():
                raise InvalidInput(f"provenance needs '{name}'")
        for name in ("input_hash", "output_hash"):
            if not SHA256.match(getattr(self, name)):
                raise InvalidInput(f"{name} must be a SHA-256 hex digest (never the text itself)")
        if self.retention_class == RetentionClass.SHORT and not self.delete_after:
            raise InvalidInput("short retention needs delete_after")

    @property
    def training_eligible(self) -> bool:
        """Provider-derived output is never eligible for training Siamsil models from this record."""
        return False


@dataclass(frozen=True)
class UsageEvent:
    """One append-only ledger entry. The latest event of a call_id decides that call's amount."""
    call_id: str
    kind: str  # reserved | settled | released | refused
    tenant_id: str
    user_id: str
    provider: str
    model: str
    amount_micro_usd: int
    input_tokens: int = 0
    output_tokens: int = 0
    estimated: bool = False
    outcome: str = ""
    at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
