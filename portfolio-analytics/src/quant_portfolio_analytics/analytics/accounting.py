"""Deterministic FIFO position and realized-profit accounting."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from ..domain import Lot, Sale, SaleCreate

_EPSILON = 1e-9


class LedgerValidationError(ValueError):
    """Raised when sale events cannot be matched to eligible acquired units."""


@dataclass(frozen=True, slots=True)
class OpenPosition:
    symbol: str
    quantity: float
    cost_basis: float

    @property
    def average_entry_price(self) -> float | None:
        return self.cost_basis / self.quantity if self.quantity > _EPSILON else None


@dataclass(frozen=True, slots=True)
class OpenLotDetail:
    lot_id: str
    portfolio_id: str
    symbol: str
    asset_name: str
    entry_date: date
    original_quantity: float
    remaining_quantity: float
    entry_price: float
    fees: float
    unit_cost: float
    remaining_cost_basis: float
    note: str


@dataclass(frozen=True, slots=True)
class RealizedSale:
    id: str | None
    symbol: str
    sold_at: datetime
    quantity: float
    sale_price: float
    fees: float
    gross_proceeds: float
    net_proceeds: float
    cost_basis: float
    realized_pnl: float
    realized_pnl_ratio: float | None
    note: str


@dataclass(frozen=True, slots=True)
class FifoLedger:
    positions: dict[str, OpenPosition]
    realized_sales: list[RealizedSale]
    open_lots: dict[str, list[OpenLotDetail]] = field(default_factory=dict)


@dataclass(slots=True)
class _OpenLot:
    lot: Lot
    remaining: float
    unit_cost: float


def _sale_sort_key(sale: Sale | SaleCreate) -> tuple[datetime, str]:
    return sale.sold_at, getattr(sale, "created_at", sale.sold_at).isoformat()


def build_fifo_ledger(
    lots: Sequence[Lot],
    sales: Sequence[Sale | SaleCreate],
    *,
    as_of: date | None = None,
) -> FifoLedger:
    """Match sales to eligible buys and return remaining cost plus realized facts."""

    cutoff = as_of or date.max
    by_symbol: dict[str, list[_OpenLot]] = {}
    all_symbols = {lot.symbol for lot in lots} | {sale.symbol for sale in sales}
    for lot in sorted(lots, key=lambda item: (item.entry_date, item.created_at.isoformat(), item.id)):
        if lot.entry_date > cutoff:
            continue
        quantity = float(lot.quantity)
        unit_cost = float(lot.entry_price) + float(lot.fees) / quantity
        by_symbol.setdefault(lot.symbol, []).append(_OpenLot(lot, quantity, unit_cost))

    realized: list[RealizedSale] = []
    for sale in sorted(sales, key=_sale_sort_key):
        if sale.sold_at.date() > cutoff:
            continue
        remaining_to_match = float(sale.quantity)
        matched_cost = 0.0
        queues = by_symbol.get(sale.symbol, [])
        for open_lot in queues:
            if open_lot.lot.entry_date > sale.sold_at.date() or remaining_to_match <= _EPSILON:
                continue
            matched = min(open_lot.remaining, remaining_to_match)
            open_lot.remaining -= matched
            remaining_to_match -= matched
            matched_cost += matched * open_lot.unit_cost
        if remaining_to_match > _EPSILON:
            available = float(sale.quantity) - remaining_to_match
            raise LedgerValidationError(
                f"Sale of {sale.quantity} {sale.symbol} at {sale.sold_at.isoformat()} "
                f"exceeds {available:g} eligible units"
            )
        quantity = float(sale.quantity)
        gross = quantity * float(sale.sale_price)
        fees = float(sale.fees)
        net = gross - fees
        pnl = net - matched_cost
        realized.append(
            RealizedSale(
                id=getattr(sale, "id", None),
                symbol=sale.symbol,
                sold_at=sale.sold_at,
                quantity=quantity,
                sale_price=float(sale.sale_price),
                fees=fees,
                gross_proceeds=gross,
                net_proceeds=net,
                cost_basis=matched_cost,
                realized_pnl=pnl,
                realized_pnl_ratio=pnl / matched_cost if matched_cost else None,
                note=sale.note,
            )
        )

    positions: dict[str, OpenPosition] = {}
    open_lots: dict[str, list[OpenLotDetail]] = {}
    for symbol in sorted(all_symbols):
        symbol_queue = by_symbol.get(symbol, [])
        quantity = sum(item.remaining for item in symbol_queue)
        cost_basis = sum(item.remaining * item.unit_cost for item in symbol_queue)
        positions[symbol] = OpenPosition(
            symbol=symbol,
            quantity=0.0 if abs(quantity) <= _EPSILON else quantity,
            cost_basis=0.0 if abs(cost_basis) <= _EPSILON else cost_basis,
        )
        open_lots[symbol] = [
            OpenLotDetail(
                lot_id=item.lot.id,
                portfolio_id=item.lot.portfolio_id,
                symbol=symbol,
                asset_name=item.lot.asset_name,
                entry_date=item.lot.entry_date,
                original_quantity=float(item.lot.quantity),
                remaining_quantity=item.remaining,
                entry_price=float(item.lot.entry_price),
                fees=float(item.lot.fees),
                unit_cost=item.unit_cost,
                remaining_cost_basis=item.remaining * item.unit_cost,
                note=item.lot.note,
            )
            for item in symbol_queue
            if item.remaining > _EPSILON
        ]
    return FifoLedger(positions=positions, realized_sales=realized, open_lots=open_lots)
