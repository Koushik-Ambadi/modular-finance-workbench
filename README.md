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

### Run both applications on Windows

No Docker or administrator access is required for the local setup (repository slug:
`modular-finance-workbench`):

1. Run `setup-apps.bat` once. It creates an ignored `.venv` under this
   repository and installs both independent packages.
2. Run `start-both.bat`. It opens one window per service layer and supervises each
   process; an abnormal exit is retried with a 2-to-30-second backoff:
   - **MCP Service Layer (`market-structure-evidence-engine`)**: `http://127.0.0.1:8765/mcp` (Streamable HTTP) and `http://127.0.0.1:8765/health` (readiness).
   - **Web UI & REST API Layer (`quant-portfolio-analytics`)**: `http://127.0.0.1:8785/` (Web UI), `http://127.0.0.1:8785/api/...` (REST JSON), `http://127.0.0.1:8785/docs` (OpenAPI), and `http://127.0.0.1:8785/health` (readiness).
3. Optional cross-service HTTP delegation: set `PORTFOLIO_API_URL=http://127.0.0.1:8785`
   for MCP HTTP delegation and `MSEE_BARS_DB_PATH` for an explicit bar-store cache path.
4. External public tunnel and reverse-proxy routing live in a separate dedicated proxy
   project. Both local services remain gateway-agnostic and support standard `root_path`,
   `X-Forwarded-*` headers (`QPA_ROOT_PATH`, `QPA_PROXY_HEADERS`, `QPA_FORWARDED_ALLOW_IPS`),
   and MCP host/origin allowlists (`MSEE_ALLOWED_HOSTS`, `MSEE_ALLOWED_ORIGINS`).

`start-structure.bat` and `start-portfolio.bat` run either service alone. The
four batch files resolve the repository root from their own location (`%~dp0`) and
can be overridden with `FINANCE_WORKBENCH_ROOT` if copied elsewhere.

Local defaults bind only to `127.0.0.1`. The runtime settings in
`config/runtime.env.example` can later bind both products to `0.0.0.0` inside
containers and mount the Portfolio database at an explicit `QPA_DB_PATH`. The
launchers do not install a service, add a firewall rule, or request elevation.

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
