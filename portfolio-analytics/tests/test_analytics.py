from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from quant_portfolio_analytics.analytics.engine import build_portfolio_series
from quant_portfolio_analytics.analytics.facts import ReturnFacts
from quant_portfolio_analytics.analytics.metrics import metric_snapshot, point_returns
from quant_portfolio_analytics.domain import Lot


def lot(entry_date: date, quantity: str, price: str) -> Lot:
    now = datetime.now(UTC)
    return Lot(
        id=f"lot-{entry_date}-{quantity}",
        portfolio_id="portfolio-1",
        symbol="TEST",
        entry_date=entry_date,
        quantity=Decimal(quantity),
        entry_price=Decimal(price),
        fees=Decimal("0"),
        note="",
        created_at=now,
        updated_at=now,
    )


def test_contribution_is_not_misclassified_as_return() -> None:
    index = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"])
    prices = {"TEST": pd.Series([100.0, 110.0, 121.0], index=index)}
    series = build_portfolio_series(
        [lot(date(2026, 1, 2), "1", "100"), lot(date(2026, 1, 5), "1", "110")],
        prices,
    )
    assert series.value.tolist() == [100.0, 220.0, 242.0]
    assert series.contributions.tolist() == [100.0, 110.0, 0.0]
    assert series.returns.tolist() == pytest.approx([0.10, 0.10])


def test_reusable_facts_match_hand_checkable_values() -> None:
    returns = pd.Series([0.10, -0.20, 0.10, 0.05], index=pd.bdate_range("2026-01-01", periods=4))
    benchmark = pd.Series([0.05, -0.10, 0.04, 0.02], index=returns.index)
    facts = ReturnFacts(returns, benchmark, periods_per_year=4, risk_free_rate=0.0)
    assert facts.maximum_drawdown == pytest.approx(-0.20)
    assert facts.current_drawdown == pytest.approx((1.1 * 0.8 * 1.1 * 1.05) / 1.1 - 1.0)
    expected_beta = np.cov(returns, benchmark, ddof=1)[0, 1] / np.var(benchmark, ddof=1)
    assert facts.beta == pytest.approx(expected_beta)
    assert facts.r_squared == pytest.approx(facts.correlation**2)
    assert facts.wealth is facts.wealth
    assert facts.aligned is facts.aligned


def test_metric_layers_are_explicit_and_unknown_is_not_zero() -> None:
    returns = pd.Series([0.01, -0.02, 0.03], index=pd.bdate_range("2026-01-01", periods=3))
    snapshot = metric_snapshot(ReturnFacts(returns))
    categories = {item.category for item in snapshot}
    assert categories == {"fact", "derived"}
    var = next(item for item in snapshot if item.id == "historical-var")
    assert var.value is None
    assert var.warning
    five_day = next(
        item for item in point_returns(ReturnFacts(returns)) if item.id == "point-return-5d"
    )
    assert five_day.value is None


def test_historical_var_and_cvar_are_positive_loss_magnitudes() -> None:
    returns = pd.Series(
        np.linspace(-0.10, 0.09, 20), index=pd.bdate_range("2026-01-01", periods=20)
    )
    facts = ReturnFacts(returns, confidence_level=0.95)
    assert facts.value_at_risk is not None and facts.value_at_risk > 0
    assert facts.conditional_value_at_risk is not None
    assert facts.conditional_value_at_risk >= facts.value_at_risk
