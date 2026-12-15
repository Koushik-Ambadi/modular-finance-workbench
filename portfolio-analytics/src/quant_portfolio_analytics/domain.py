"""Validated API and domain contracts for portfolios and entry lots."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
import math
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _normalized_symbol(value: str) -> str:
    symbol = value.strip().upper()
    if not symbol or len(symbol) > 32:
        raise ValueError("symbol must contain 1 to 32 characters")
    allowed = set("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789^.-=_")
    if any(character not in allowed for character in symbol):
        raise ValueError("symbol contains unsupported characters")
    return symbol


class ContractModel(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class PortfolioCreate(ContractModel):
    name: str = Field(min_length=1, max_length=100)
    benchmark_symbol: str = "^NSEI"
    currency: str = Field(default="INR", min_length=3, max_length=3)
    description: str = Field(default="", max_length=500)
    group_name: str = Field(default="Main", max_length=50)

    @field_validator("benchmark_symbol")
    @classmethod
    def normalize_benchmark(cls, value: str) -> str:
        return _normalized_symbol(value)

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        currency = value.upper()
        if not currency.isalpha():
            raise ValueError("currency must be a three-letter code")
        return currency


class PortfolioUpdate(PortfolioCreate):
    pass


class Portfolio(PortfolioCreate):
    id: str
    created_at: datetime
    updated_at: datetime


class LotCreate(ContractModel):
    symbol: str
    asset_name: str = Field(default="", max_length=120)
    entry_date: date
    quantity: Decimal = Field(gt=0, decimal_places=8, max_digits=24)
    entry_price: Decimal = Field(ge=0, decimal_places=8, max_digits=24)
    fees: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=8, max_digits=24)
    note: str = Field(default="", max_length=2000)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return _normalized_symbol(value)


class LotUpdate(LotCreate):
    pass


class Lot(LotCreate):
    id: str
    portfolio_id: str
    created_at: datetime
    updated_at: datetime


class SaleCreate(ContractModel):
    symbol: str
    sold_at: datetime
    quantity: Decimal = Field(gt=0, decimal_places=8, max_digits=24)
    sale_price: Decimal = Field(gt=0, decimal_places=8, max_digits=24)
    fees: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=8, max_digits=24)
    note: str = Field(default="", max_length=2000)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return _normalized_symbol(value)

    @field_validator("sold_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("sold_at must include a timezone offset")
        return value


class SaleUpdate(SaleCreate):
    pass


class Sale(SaleCreate):
    id: str
    portfolio_id: str
    created_at: datetime
    updated_at: datetime


class PortfolioDetail(Portfolio):
    lots: list[Lot]
    sales: list[Sale]


FeedbackCategory = Literal["bug", "feature", "strategy", "idea", "plan", "other"]
FeedbackPriority = Literal["low", "medium", "high", "critical"]
FeedbackStatus = Literal["open", "triaged", "in_progress", "resolved", "deferred"]


class FeedbackCreate(ContractModel):
    category: FeedbackCategory
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=5000)
    source: str = Field(default="user_interaction", max_length=100)
    endpoint: str = Field(default="", max_length=200)
    priority: FeedbackPriority = "medium"
    tags: str = Field(default="", max_length=300)
    metadata: dict[str, Any] = Field(default_factory=dict)


class FeedbackUpdate(ContractModel):
    status: FeedbackStatus | None = None
    priority: FeedbackPriority | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, min_length=1, max_length=5000)
    tags: str | None = Field(default=None, max_length=300)
    resolution_note: str | None = Field(default=None, max_length=2000)
    metadata: dict[str, Any] | None = None


class Feedback(FeedbackCreate):
    id: str
    status: FeedbackStatus = "open"
    resolution_note: str = ""
    created_at: datetime
    updated_at: datetime


TriggerType = Literal[
    "price_above",
    "price_below",
    "trailing_stop",
    "atr_band",
    "consecutive_breaches",
    "volume_spike",
]
AlertSeverity = Literal["info", "medium", "high", "critical"]
AlertStatus = Literal["active", "triggered", "cancelled", "acknowledged"]


class AlertCreate(ContractModel):
    symbol: str
    portfolio_id: str | None = None
    trigger_type: TriggerType
    target_value: float
    secondary_value: float | None = None
    severity: AlertSeverity = "high"
    action_message: str = Field(min_length=1, max_length=1000)
    tags: str = Field(default="", max_length=300)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return _normalized_symbol(value)

    @field_validator("target_value")
    @classmethod
    def validate_target_value(cls, value: float) -> float:
        if not math.isfinite(value) or value <= 0:
            raise ValueError("target_value must be a finite number greater than zero")
        return value

    @field_validator("secondary_value")
    @classmethod
    def validate_secondary_value(cls, value: float | None) -> float | None:
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError("secondary_value must be a finite non-negative number")
        return value

    @model_validator(mode="after")
    def validate_trigger_parameters(self) -> AlertCreate:
        if self.trigger_type == "consecutive_breaches":
            if self.secondary_value is not None and self.secondary_value < 1:
                raise ValueError("consecutive_breaches requires secondary_value >= 1")
        elif self.trigger_type == "volume_spike":
            if self.secondary_value is not None and self.secondary_value < 2:
                raise ValueError("volume_spike requires secondary_value >= 2")
        return self


class AlertUpdate(ContractModel):
    status: AlertStatus | None = None
    target_value: float | None = None
    secondary_value: float | None = None
    action_message: str | None = Field(default=None, min_length=1, max_length=1000)
    severity: AlertSeverity | None = None
    metadata: dict[str, Any] | None = None

    @field_validator("target_value")
    @classmethod
    def validate_target_value(cls, value: float | None) -> float | None:
        if value is not None and (not math.isfinite(value) or value <= 0):
            raise ValueError("target_value must be a finite number greater than zero")
        return value

    @field_validator("secondary_value")
    @classmethod
    def validate_secondary_value(cls, value: float | None) -> float | None:
        if value is not None and (not math.isfinite(value) or value < 0):
            raise ValueError("secondary_value must be a finite non-negative number")
        return value


class Alert(AlertCreate):
    id: str
    status: AlertStatus = "active"
    created_at: datetime
    updated_at: datetime
    triggered_at: datetime | None = None
    last_checked_at: datetime | None = None
    last_evaluated_price: float | None = None


class DividendCreate(ContractModel):
    symbol: str
    asset_name: str = Field(default="", max_length=120)
    isin: str = Field(default="", max_length=30)
    ex_date: date
    shares: Decimal = Field(gt=0, decimal_places=8, max_digits=24)
    dividend_per_share: Decimal = Field(ge=0, decimal_places=8, max_digits=24)
    net_amount: Decimal = Field(ge=0, decimal_places=8, max_digits=24)
    tax_deducted: Decimal = Field(default=Decimal("0"), ge=0, decimal_places=8, max_digits=24)
    note: str = Field(default="", max_length=2000)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return _normalized_symbol(value)


class DividendUpdate(DividendCreate):
    pass


class Dividend(DividendCreate):
    id: str
    portfolio_id: str
    created_at: datetime
    updated_at: datetime


class PortfolioChargeCreate(ContractModel):
    category: str = Field(min_length=1, max_length=60)
    amount: Decimal = Field(ge=0, decimal_places=8, max_digits=24)
    period_start: date | None = None
    period_end: date | None = None
    description: str = Field(default="", max_length=500)


class PortfolioCharge(PortfolioChargeCreate):
    id: str
    portfolio_id: str
    created_at: datetime
    updated_at: datetime

