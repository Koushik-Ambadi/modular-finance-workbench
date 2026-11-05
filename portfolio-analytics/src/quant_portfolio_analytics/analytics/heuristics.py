"""Transparent investigation flags; these are deliberately not financial facts."""

from __future__ import annotations

from typing import Any


def _value(metrics: list[dict[str, Any]], metric_id: str) -> float | None:
    item = next((metric for metric in metrics if metric["id"] == metric_id), None)
    return item["value"] if item and isinstance(item["value"], (int, float)) else None


def investigation_flags(
    portfolio_metrics: list[dict[str, Any]],
    holdings: list[dict[str, Any]],
    concentration: dict[str, float],
) -> list[dict[str, Any]]:
    flags: list[dict[str, Any]] = []

    largest_weight = concentration.get("largest_weight", 0.0)
    hhi = concentration.get("herfindahl_index", 0.0)
    if largest_weight >= 0.35 or hhi >= 0.25:
        flags.append(
            {
                "id": "H-CONCENTRATION-001",
                "category": "heuristic",
                "subject": "portfolio",
                "severity": "review",
                "rule": "largest_weight >= 35% OR herfindahl_index >= 0.25",
                "observed": {"largest_weight": largest_weight, "herfindahl_index": hhi},
                "message": "Position concentration is high enough to merit exposure review.",
            }
        )

    current_drawdown = _value(portfolio_metrics, "current-drawdown")
    if current_drawdown is not None and current_drawdown <= -0.15:
        flags.append(
            {
                "id": "H-DRAWDOWN-001",
                "category": "heuristic",
                "subject": "portfolio",
                "severity": "review",
                "rule": "current_drawdown <= -15%",
                "observed": {"current_drawdown": current_drawdown},
                "message": "The portfolio remains materially below its prior performance peak.",
            }
        )

    cvar = _value(portfolio_metrics, "historical-cvar")
    if cvar is not None and cvar >= 0.03:
        flags.append(
            {
                "id": "H-TAIL-001",
                "category": "heuristic",
                "subject": "portfolio",
                "severity": "review",
                "rule": "historical_cvar_95 >= 3% daily loss",
                "observed": {"historical_cvar": cvar},
                "message": (
                    "Observed daily tail losses are large enough to inspect the underlying "
                    "dates and holdings."
                ),
            }
        )

    for holding in holdings:
        metrics = holding["metrics"]
        beta = _value(metrics, "beta")
        alpha = _value(metrics, "jensen-alpha")
        if beta is not None and beta >= 1.30:
            flags.append(
                {
                    "id": "H-BETA-001",
                    "category": "heuristic",
                    "subject": holding["symbol"],
                    "severity": "inspect",
                    "rule": "beta >= 1.30",
                    "observed": {"beta": beta},
                    "message": "This holding has shown materially amplified benchmark sensitivity.",
                }
            )
        if alpha is not None and alpha <= -0.10:
            flags.append(
                {
                    "id": "H-ALPHA-001",
                    "category": "heuristic",
                    "subject": holding["symbol"],
                    "severity": "inspect",
                    "rule": "annualized Jensen alpha <= -10%",
                    "observed": {"jensen_alpha": alpha},
                    "message": (
                        "Risk-adjusted historical performance warrants investigation against "
                        "its benchmark relation."
                    ),
                }
            )
    return flags
