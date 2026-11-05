from pathlib import Path


def test_portfolio_product_has_no_structure_engine_import() -> None:
    source_root = Path(__file__).parents[1] / "src" / "quant_portfolio_analytics"
    for path in source_root.rglob("*.py"):
        assert "market_structure_evidence_engine" not in path.read_text(encoding="utf-8")
