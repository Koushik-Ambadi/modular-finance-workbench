# Modular Finance Analytics Workbench

> **Status:** umbrella repository for independently owned finance products.
> Current products are portfolio analytics and market-structure evidence.

This workbench contains modular personal finance and market-analysis tools.
Its market-structure product measures how supplied structures relate to
declared OHLCV data and returns traceable observations. Its portfolio product
calculates transaction-aware portfolio facts. These products retain their own
contracts and do not issue trade decisions or recommendations. See
[`docs/README.md`](docs/README.md) for authoritative project records and
[`reference/legacy/`](reference/legacy/) for non-authoritative prototype
material. The recovered design discussion is archived under
[`reference/discussions/`](reference/discussions/).

## Product boundaries

- **Market structure:** user-provided structures and OHLCV → separate, versioned observations.
- **Portfolio analytics:** dated portfolio lots and market data → portfolio accounting facts and metrics.
- **Umbrella:** navigation and shared project governance; no cross-product runtime dependency until a separately reviewed shared contract is justified.
- **Out of scope today:** automatic trade decisions/execution and a unified agent that silently mixes product evidence.

See [`docs/README.md`](docs/README.md) for repository records and [`portfolio-analytics/docs/README.md`](portfolio-analytics/docs/README.md) for portfolio product records.

## Development

The market-structure package is under `src/market_structure_evidence_engine/`;
the portfolio product is separately packaged under `portfolio-analytics/`.
Follow each product's own setup and documentation entry points.

## Legacy references

- [`reference/legacy/workspace-poc/`](reference/legacy/workspace-poc/) contains files from the original workspace POC.
- [`reference/legacy/structure-eval-python-poc/`](reference/legacy/structure-eval-python-poc/) contains a snapshot of the more developed Python prototype from `D:\structureEval`.

These are historical references, not the new implementation or normative specifications.

## Portfolio analytics product

[`portfolio-analytics/`](portfolio-analytics/) is an independently packaged
portfolio facts dashboard. It shares this Git repository and reusable skills
checkout, but it does not import the structure package or share domain
contracts. Its authoritative documentation starts at
[`portfolio-analytics/docs/README.md`](portfolio-analytics/docs/README.md).
