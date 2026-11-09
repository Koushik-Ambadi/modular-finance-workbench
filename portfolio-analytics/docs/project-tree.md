# Project Tree

| Path / key file | Responsibility | Entry point / public interface | Direct upstream -> downstream | Owner |
|---|---|---|---|---|
| `pyproject.toml` | Independent product packaging and quality configuration | `pip install -e .[dev]` | package metadata -> build/test tools | Architecture |
| `src/quant_portfolio_analytics/domain.py` | Typed portfolio and lot contracts | Pydantic/domain models | API payloads -> repositories/services | Data platform module |
| `src/quant_portfolio_analytics/storage.py` | SQLite schema and repositories | `Database`, repositories | services -> SQLite | Data platform module |
| `src/quant_portfolio_analytics/market_data.py` | Cache coverage and Yahoo adapter | `CachedMarketDataService` | storage/provider -> normalized bars | Data platform module |
| `src/quant_portfolio_analytics/analytics/accounting.py` | FIFO sale matching and open-position cost | `build_fifo_ledger` | buy/sale ledger -> realized/open facts | Analytics module |
| `src/quant_portfolio_analytics/analytics/` | Series construction, fact graph, metrics, heuristics | `AnalyticsEngine.analyze` | bars/lots -> snapshot | Analytics module |
| `src/quant_portfolio_analytics/api.py` | HTTP composition and lifecycle | `app` | browser/API -> services | Application module |
| `src/quant_portfolio_analytics/cli.py` | Environment-configurable HTTP process entry | `portfolio-dashboard` | host/port environment -> Uvicorn/API | Application module |
| `src/quant_portfolio_analytics/static/` | Dependency-free dashboard | `/` | API JSON -> human view | Application module |
| `tests/` | Unit, contract, integration verification | `pytest` | fixtures -> quality evidence | Testing |
| `docs/` | Product-specific engineering evidence | `docs/README.md` | implementation -> maintainers | Documentation index |
| `../scripts/windows/` and `../start-portfolio.bat` | Shared non-admin setup and supervised local startup | `start-portfolio.bat` | repository environment -> portfolio process | Root runtime documentation |

