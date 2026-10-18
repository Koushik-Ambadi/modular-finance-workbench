from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from core.config import BREAKOUT_CONFIRM_BARS, REACTION_WINDOW, ZONE_BUFFER_ATR
from core.types import Breakout, Level, StructureInput, Touch
from data.loader import _slice_dates, load_ohlcv, resample_to_timeframe
from engine.evaluation import evaluate_level
from engine.structure import build_level, compute_strength
from features.atr import add_atr_columns
from utils.json_safe import make_json_safe


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return default
    return result if pd.notna(result) else default


def _canonical_kind(kind: str | None) -> str:
    raw = str(kind or "level").strip().lower()
    if "trend" in raw:
        return "trendline"
    if "fib" in raw:
        return "fib"
    if "support" in raw and "resistance" not in raw:
        return "support"
    if "resistance" in raw and "support" not in raw:
        return "resistance"
    return "level"


def _parse_timeframe(value: str | None) -> dict[str, Any]:
    raw = str(value or "1D").strip()
    if raw in {"1D", "1d"}:
        return {"raw": raw, "unit": "day", "size": 1}
    if raw in {"1W", "1w"}:
        return {"raw": raw, "unit": "week", "size": 1}
    if raw in {"1M", "1m"}:
        return {"raw": raw, "unit": "month", "size": 1}

    import re

    match = re.fullmatch(r"(\d+)\s*([DdWwMmHh])", raw)
    if not match:
        return {"raw": raw, "unit": "unknown", "size": 1}

    size = int(match.group(1))
    unit = match.group(2)
    if unit in {"D", "d"}:
        return {"raw": raw, "unit": "day", "size": size}
    if unit in {"W", "w"}:
        return {"raw": raw, "unit": "week", "size": size}
    if unit == "M":
        return {"raw": raw, "unit": "month", "size": size}
    if unit in {"H", "h"}:
        return {"raw": raw, "unit": "hour", "size": size}
    return {"raw": raw, "unit": "unknown", "size": size}


def _frame_label(timestamp: pd.Timestamp, timeframe: str) -> str:
    spec = _parse_timeframe(timeframe)
    ts = pd.Timestamp(timestamp)

    if spec["unit"] == "week":
        start = ts.normalize()
        end = start + pd.Timedelta(days=7 * spec["size"] - 1)
        return f"{start.date().isoformat()}..{end.date().isoformat()} ({spec['size']}W)"

    if spec["unit"] == "month":
        start = ts.to_period("M").start_time.normalize()
        end = (start + pd.offsets.MonthEnd(spec["size"])).normalize()
        return f"{start.date().isoformat()}..{end.date().isoformat()} ({spec['size']}M)"

    if spec["unit"] == "hour":
        start = ts.floor("H")
        end = start + pd.Timedelta(hours=spec["size"]) - pd.Timedelta(seconds=1)
        return f"{start.isoformat()}..{end.isoformat()} ({spec['size']}H)"

    return ts.date().isoformat()


def _touch_direction(close: float, reference: float) -> str:
    return "from_above" if close >= reference else "from_below"


def _reaction_history_label(touch: Touch, timeframe: str) -> str:
    return _frame_label(pd.Timestamp(touch.time), timeframe)


def _fit_trendline(anchors: list[tuple[pd.Timestamp, float]]) -> tuple[float, float, pd.Timestamp]:
    """
    Fit a simple line to anchor points, but never let bad geometry crash the pipeline.
    Duplicate dates or nearly-flat inputs collapse to a zero-slope fallback.
    """
    ordered = sorted(anchors, key=lambda item: item[0])
    base_date = ordered[0][0]

    x_values: list[float] = []
    y_values: list[float] = []
    seen: dict[float, list[float]] = {}

    for anchor_date, anchor_price in ordered:
        day_offset = float((anchor_date - base_date).days)
        seen.setdefault(day_offset, []).append(float(anchor_price))

    for day_offset, prices in seen.items():
        x_values.append(day_offset)
        y_values.append(float(np.mean(prices)))

    x = np.array(x_values, dtype=float)
    y = np.array(y_values, dtype=float)

    if len(x) < 2 or np.allclose(x, x[0]) or np.allclose(y, y[0]):
        return 0.0, float(np.mean(y)) if len(y) else 0.0, base_date

    try:
        slope, intercept = np.polyfit(x, y, 1)
    except Exception:
        slope = 0.0
        intercept = float(np.mean(y))

    if not np.isfinite(slope):
        slope = 0.0
    if not np.isfinite(intercept):
        intercept = float(np.mean(y)) if len(y) else 0.0

    return float(slope), float(intercept), base_date


def _to_touch_dicts(level: Level, timeframe: str) -> list[dict[str, Any]]:
    output = []
    for touch in level.touches:
        output.append(
            {
                "t": _reaction_history_label(touch, timeframe),
                "p": round(_safe_float(touch.price), 4),
                "d": touch.direction,
                "r": round(_safe_float(touch.reaction), 4),
            }
        )
    return output


def _to_breakout_dicts(level: Level, timeframe: str) -> list[dict[str, Any]]:
    output = []
    for breakout in level.breakouts:
        output.append(
            {
                "t": _frame_label(pd.Timestamp(breakout.time), timeframe),
                "p": round(_safe_float(breakout.price), 4),
                "d": breakout.direction,
                "ok": bool(breakout.confirmed),
                "fail": bool(breakout.failed),
                "from": breakout.transition_from,
                "to": breakout.transition_to,
                "score": round(_safe_float(getattr(breakout, "confirmation_score", 0.0)), 4),
            }
        )
    return output


def _build_structure_request(
    raw: dict[str, Any],
    default_timeframe: str,
    default_window: tuple[str | None, str | None],
    request_defaults: dict[str, Any] | None = None,
) -> StructureInput:
    request_defaults = request_defaults or {}
    kind = str(raw.get("kind") or raw.get("type") or "level")
    timeframe = str(raw.get("timeframe") or default_timeframe)
    if timeframe == "1m":
        timeframe = "1M"
    date_from = raw.get("date_from") or raw.get("from") or default_window[0]
    date_to = raw.get("date_to") or raw.get("to") or default_window[1]
    points = raw.get("points") or raw.get("anchors")

    fib_ratio = raw.get("fib_ratio")
    if fib_ratio is None:
        fib_ratio = raw.get("ratio")

    price = raw.get("price")
    if price is None and points and len(points) >= 2 and fib_ratio is not None:
        p1 = _safe_float(points[0].get("price"), 0.0)
        p2 = _safe_float(points[1].get("price"), 0.0)
        price = p1 + (p2 - p1) * _safe_float(fib_ratio, 0.0)

    if price is None and points and len(points) >= 1:
        price = _safe_float(points[0].get("price"), 0.0)

    return StructureInput(
        label=str(raw.get("label") or raw.get("id") or raw.get("name") or kind),
        kind=kind,
        price=_safe_float(price, 0.0),
        timeframe=timeframe,
        date_from=date_from,
        date_to=date_to,
        zone_buffer_atr=_safe_float(raw.get("zone_buffer_atr"), _safe_float(request_defaults.get("zone_buffer_atr"), ZONE_BUFFER_ATR)),
        zone_mode=str(raw.get("zone_mode") or request_defaults.get("zone_mode") or "atr_symmetric"),
        strictness=str(raw.get("strictness") or request_defaults.get("strictness") or "balanced"),
        notes=str(raw.get("notes") or ""),
        points=points,
        fib_ratio=_safe_float(fib_ratio, 0.0) if fib_ratio is not None else None,
        profile=raw.get("profile") if isinstance(raw.get("profile"), dict) else dict(request_defaults),
        user_overrides=raw.get("user_overrides") if isinstance(raw.get("user_overrides"), dict) else None,
        touch_use_wicks=raw.get("touch_use_wicks", request_defaults.get("touch_use_wicks")),
        touch_use_body=raw.get("touch_use_body", request_defaults.get("touch_use_body")),
        touch_proximity_atr=_safe_float(raw.get("touch_proximity_atr"), _safe_float(request_defaults.get("touch_proximity_atr"), 0.25)),
        reaction_window=raw.get("reaction_window", request_defaults.get("reaction_window")),
        breakout_confirm_bars=raw.get("breakout_confirm_bars", request_defaults.get("breakout_confirm_bars")),
        breakout_atr_expansion=raw.get("breakout_atr_expansion", request_defaults.get("breakout_atr_expansion")),
        breakout_volume_participation=raw.get("breakout_volume_participation", request_defaults.get("breakout_volume_participation")),
        breakout_follow_through_bars=raw.get("breakout_follow_through_bars", request_defaults.get("breakout_follow_through_bars")),
        touch_spacing_bars=raw.get("touch_spacing_bars", request_defaults.get("touch_spacing_bars")),
    )


def _normalized_window(request: dict[str, Any]) -> tuple[str | None, str | None]:
    start = request.get("date_from") or request.get("from") or request.get("start")
    end = request.get("date_to") or request.get("to") or request.get("end")
    return start, end


def _load_market_data(request: dict[str, Any]) -> pd.DataFrame:
    ticker = request["ticker"]
    interval = str(request.get("interval") or "1d")
    start, end = _normalized_window(request)

    history = load_ohlcv(
        ticker=ticker,
        period=str(request.get("period") or "max"),
        interval=interval,
        start=start,
        end=end,
        force_refresh=bool(request.get("force_refresh", False)),
    )

    if history.empty:
        return history

    timeframe = str(request.get("timeframe") or interval)
    if timeframe != interval:
        history = resample_to_timeframe(history, timeframe)

    history = _slice_dates(history, start, end)
    history = add_atr_columns(history)
    history["idx"] = history.index
    return history.reset_index(drop=True)


def _build_trendline_level(structure: StructureInput, history: pd.DataFrame) -> Level:
    if not structure.points or len(structure.points) < 2:
        raise ValueError(f"Trendline '{structure.label}' needs at least two points.")

    profile = structure.profile or {}
    anchors = []
    for point in structure.points:
        dt = pd.to_datetime(point.get("date") or point.get("time") or point.get("at"), errors="coerce")
        if pd.isna(dt):
            continue
        anchors.append((dt, _safe_float(point.get("price"), 0.0)))

    if len(anchors) < 2:
        raise ValueError(f"Trendline '{structure.label}' needs at least two valid anchor dates.")

    slope, intercept, base_date = _fit_trendline(anchors)
    median_atr = float(history["atr_14"].dropna().median()) if "atr_14" in history.columns and not history.empty else 1.0
    zone_buffer = max(median_atr * _safe_float(profile.get("zone_buffer_atr"), structure.zone_buffer_atr), 0.5)

    touches: list[Touch] = []
    breakouts: list[Breakout] = []
    prev_relation: str | None = None
    prev_interaction = False
    prev_close: float | None = None
    current_role = "support"
    touch_spacing_bars = int(profile.get("touch_spacing_bars", 1) or 1)
    reaction_window = int(profile.get("reaction_window", BREAKOUT_CONFIRM_BARS) or BREAKOUT_CONFIRM_BARS)
    touch_use_wicks = bool(profile.get("touch_use_wicks", True))
    touch_use_body = bool(profile.get("touch_use_body", True))
    touch_proximity_atr = _safe_float(profile.get("touch_proximity_atr"), 0.25)
    last_touch_bar: int | None = None

    for idx, row in history.iterrows():
        prior_interaction = prev_interaction
        ts = pd.Timestamp(row["datetime"])
        line_price = float(intercept + slope * (ts - base_date).days)
        close = _safe_float(row["close"])
        atr = max(_safe_float(row.get("atr_14"), median_atr), 1e-6)
        zone_low = line_price - zone_buffer
        zone_high = line_price + zone_buffer
        relation = "inside_zone" if zone_low <= close <= zone_high else "outside_above" if close > zone_high else "outside_below"

        body_high = max(_safe_float(row.get("open")), close)
        body_low = min(_safe_float(row.get("open")), close)
        body_overlap = touch_use_body and body_high >= zone_low and body_low <= zone_high
        wick_overlap = touch_use_wicks and _safe_float(row.get("high")) >= zone_low and _safe_float(row.get("low")) <= zone_high
        near_zone = abs(close - line_price) <= atr * touch_proximity_atr
        is_touch = body_overlap or wick_overlap or near_zone

        if last_touch_bar is not None and (int(row.get("idx", idx)) - last_touch_bar) < touch_spacing_bars:
            is_touch = False

        if is_touch:
            touch_direction = _touch_direction(close, line_price)

            future = history.iloc[idx + 1 : idx + 1 + reaction_window]
            future_low = _safe_float(future["low"].min(), close) if not future.empty else close
            future_high = _safe_float(future["high"].max(), close) if not future.empty else close
            if touch_direction == "from_above":
                favorable = max(future_high - close, 0.0) / atr
                adverse = max(close - future_low, 0.0) / atr
                wick = max(body_low - _safe_float(row["low"]), 0.0) / atr
            else:
                favorable = max(close - future_low, 0.0) / atr
                adverse = max(future_high - close, 0.0) / atr
                wick = max(_safe_float(row["high"]) - body_high, 0.0) / atr

            duration = 1
            for j in range(idx + 1, min(len(history), idx + 1 + 20)):
                next_close = _safe_float(history.iloc[j]["close"])
                next_line = float(intercept + slope * (pd.Timestamp(history.iloc[j]["datetime"]) - base_date).days)
                if abs(next_close - next_line) <= zone_buffer:
                    duration += 1
                else:
                    break

            touches.append(
                Touch(
                    time=ts,
                    price=close,
                    direction=touch_direction,
                    atr=atr,
                    reaction=round(favorable, 4),
                    favorable_reaction=round(favorable, 4),
                    adverse_excursion=round(adverse, 4),
                    wick=round(wick, 4),
                    volume=round(_safe_float(row.get("volume"), 1.0), 4),
                    duration=duration,
                    bar_index=int(row.get("idx", idx)),
                    zone_state=relation,
                    role=current_role,
                )
            )
            last_touch_bar = int(row.get("idx", idx))
            prev_interaction = True

        breakout_dir = None
        if prev_close is not None and prior_interaction and prev_relation == "inside_zone":
            if prev_close <= zone_high and close > zone_high and current_role == "resistance":
                breakout_dir = "up"
            elif prev_close >= zone_low and close < zone_low and current_role == "support":
                breakout_dir = "down"

        if breakout_dir is not None:
            future = history.iloc[idx + 1 : idx + 1 + BREAKOUT_CONFIRM_BARS + 1]
            held = 0
            for _, future_row in future.iterrows():
                future_close = _safe_float(future_row["close"])
                if breakout_dir == "up" and future_close > zone_high:
                    held += 1
                elif breakout_dir == "down" and future_close < zone_low:
                    held += 1
                else:
                    break
            confirmed = held >= BREAKOUT_CONFIRM_BARS
            breakouts.append(
                Breakout(
                    time=ts,
                    price=close,
                    direction=breakout_dir,
                    atr=atr,
                    close_beyond=True,
                    confirmed=confirmed,
                    failed=not confirmed,
                    bars_held=held,
                    transition_from=prev_relation or "",
                    transition_to=relation,
                    role_before=current_role,
                    role_after=("support" if current_role == "resistance" and breakout_dir == "up" else "resistance" if current_role == "support" and breakout_dir == "down" else current_role),
                    confirmation_score=1.0 if confirmed else 0.0,
                )
            )
            if confirmed:
                current_role = "support" if current_role == "resistance" and breakout_dir == "up" else "resistance" if current_role == "support" and breakout_dir == "down" else current_role
                level.state = "broken"
            prev_interaction = False

        prev_relation = relation
        prev_close = close

    level = Level(input=structure)
    level.zone_low = float(intercept + slope * (history["datetime"].iloc[0] - base_date).days) - zone_buffer
    level.zone_high = float(intercept + slope * (history["datetime"].iloc[0] - base_date).days) + zone_buffer
    level.touches = touches
    level.breakouts = breakouts
    level.current_role = current_role
    level.zone_state = prev_relation or "inside_zone"
    level.lifecycle = "flipped" if any(b.confirmed for b in breakouts) else "fresh" if not touches else "defended"
    return level


def _build_level_report(structure: StructureInput, history: pd.DataFrame) -> dict[str, Any]:
    if _canonical_kind(structure.kind) == "trendline":
        level = _build_trendline_level(structure, history)
        line_output = {
            "anchors": [
                {
                    "t": _frame_label(
                        pd.Timestamp(point.get("date") or point.get("time") or point.get("at")),
                        structure.timeframe,
                    ),
                    "p": _safe_float(point.get("price"), 0.0),
                }
                for point in (structure.points or [])
                if pd.notna(pd.to_datetime(point.get("date") or point.get("time") or point.get("at"), errors="coerce"))
            ]
        }
    else:
        level = build_level(structure=structure, df=history, atr_col="atr_14")
        line_output = None

    evaluation = evaluate_level(level)
    strength = dict(evaluation.get("strength") or {})
    strength["signals"] = evaluation.get("signals", [])
    score = _safe_float(strength.get("score"), 0.0)
    strength["behavior"] = strength.get("label") or (
        "strong" if score >= 0.7 else "weak" if score < 0.4 else "neutral"
    )

    report: dict[str, Any] = {
        "label": structure.label,
        "kind": _canonical_kind(structure.kind),
        "window": {
            "from": structure.date_from,
            "to": structure.date_to,
            "frame": structure.timeframe,
        },
        "state": getattr(level, "state", "active"),
        "lifecycle": getattr(level, "lifecycle", "fresh"),
        "role": getattr(level, "current_role", structure.kind),
        "zone_state": getattr(level, "zone_state", "inside_zone"),
        "touches": _to_touch_dicts(level, structure.timeframe),
        "strength": strength,
    }

    if level.breakouts:
        report["breakouts"] = _to_breakout_dicts(level, structure.timeframe)

    if line_output is not None:
        report["line"] = {
            **line_output,
            "state": getattr(level, "state", "active"),
            "role": getattr(level, "current_role", structure.kind),
        }
    else:
        report["zone"] = {
            "low": round(_safe_float(level.zone_low), 4),
            "high": round(_safe_float(level.zone_high), 4),
        }

    if _canonical_kind(structure.kind) == "fib" and structure.fib_ratio is not None:
        report["fib"] = {
            "ratio": round(_safe_float(structure.fib_ratio), 4)
        }

    return report


def build_pipeline_report(request: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise ValueError("Request must be a JSON object.")

    ticker = request.get("ticker") or request.get("stock") or request.get("symbol")
    if not ticker:
        raise ValueError("Request needs a ticker/stock/symbol value.")

    default_timeframe = str(request.get("timeframe") or request.get("interval") or "1D")
    if default_timeframe == "1m":
        default_timeframe = "1M"
    default_window = _normalized_window(request)
    history = _load_market_data({**request, "ticker": ticker, "timeframe": default_timeframe})

    if history.empty:
        raise ValueError(f"No data returned for ticker {ticker}.")

    raw_structures = request.get("structures")
    if raw_structures is None and request.get("structure") is not None:
        raw_structures = [request.get("structure")]
    if isinstance(raw_structures, dict):
        raw_structures = [raw_structures]
    raw_structures = raw_structures or []

    request_defaults = {
        "zone_mode": request.get("zone_mode", "atr_symmetric"),
        "strictness": request.get("strictness", "balanced"),
        "touch_use_wicks": request.get("touch_use_wicks", True),
        "touch_use_body": request.get("touch_use_body", True),
        "touch_proximity_atr": request.get("touch_proximity_atr", 0.25),
        "reaction_window": request.get("reaction_window", REACTION_WINDOW),
        "breakout_confirm_bars": request.get("breakout_confirm_bars", BREAKOUT_CONFIRM_BARS),
        "breakout_atr_expansion": request.get("breakout_atr_expansion"),
        "breakout_volume_participation": request.get("breakout_volume_participation"),
        "breakout_follow_through_bars": request.get("breakout_follow_through_bars"),
        "touch_spacing_bars": request.get("touch_spacing_bars"),
        "volatility": request.get("volatility"),
        "instrument": request.get("instrument"),
    }

    structures = [
        _build_structure_request(item, default_timeframe, default_window, request_defaults)
        for item in raw_structures
        if isinstance(item, dict)
    ]
    reports = [_build_level_report(structure, history) for structure in structures]

    return make_json_safe(
        {
            "ticker": ticker,
            "window": {
                "from": default_window[0],
                "to": default_window[1],
            },
            "frame": default_timeframe,
            "frame_role": "macro_regime" if str(default_timeframe).lower() in {"1w"} or str(default_timeframe).startswith("1M") else "primary",
            "bars": len(history),
            "profile": request_defaults,
            "structures": reports,
        }
    )


def _load_request(args: argparse.Namespace) -> dict[str, Any]:
    if args.input_file:
        return json.loads(Path(args.input_file).read_text(encoding="utf-8-sig"))
    if args.input_json:
        return json.loads(args.input_json)
    if not sys.stdin.isatty():
        text = sys.stdin.read().strip()
        if text:
            return json.loads(text)
    raise SystemExit("Provide --input-file, --input-json, or pipe JSON into stdin.")


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run the structure pipeline and emit compact JSON.")
    parser.add_argument("--input-file", help="Path to a JSON request file.")
    parser.add_argument("--input-json", help="Inline JSON request string.")
    parser.add_argument("--output-file", help="Optional file to write the JSON report.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    request = _load_request(args)
    report = build_pipeline_report(request)
    payload = json.dumps(report, indent=2)

    if args.output_file:
        Path(args.output_file).write_text(payload, encoding="utf-8")
    else:
        print(payload)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
