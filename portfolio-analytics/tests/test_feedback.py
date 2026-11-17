from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from quant_portfolio_analytics.api import create_app
from quant_portfolio_analytics.config import Settings
from quant_portfolio_analytics.domain import FeedbackCreate, FeedbackUpdate
from quant_portfolio_analytics.storage import Database, FeedbackRepository


def test_feedback_repository_lifecycle_and_consolidation(tmp_path: Path) -> None:
    db = Database(tmp_path / "feedback_test.sqlite3")
    db.initialize()
    repo = FeedbackRepository(db)

    # 1. Create items across categories
    bug_item = repo.create(
        FeedbackCreate(
            category="bug",
            title="Sort indicator reversed on column click",
            description="When sorting by weight descending, arrow initially shows ascending.",
            source="user_interaction",
            endpoint="/api/portfolios/holdings",
            priority="high",
            tags="ui, table, sorting",
            metadata={"browser": "Chrome", "os": "Windows"},
        )
    )
    assert bug_item.id
    assert bug_item.category == "bug"
    assert bug_item.status == "open"
    assert bug_item.metadata["browser"] == "Chrome"

    feature_item = repo.create(
        FeedbackCreate(
            category="feature",
            title="Export portfolio summary to CSV",
            description="Add one-click CSV download for tax and accounting audits.",
            source="user_interaction",
            endpoint="/api/portfolios",
            priority="medium",
            tags="export, csv, accounting",
        )
    )

    strategy_item = repo.create(
        FeedbackCreate(
            category="strategy",
            title="Momentum breakout 50-SMA confluence",
            description="Test entry when price bounces off 50 SMA with volume expansion > 1.5x.",
            source="model_finding",
            endpoint="evaluate_market_structure",
            priority="medium",
            tags="strategy, sma, momentum",
        )
    )

    plan_item = repo.create(
        FeedbackCreate(
            category="plan",
            title="v2.5 Modular Multi-currency Support",
            description="Extend database schema to support USD assets alongside INR.",
            source="roadmap_planning",
            priority="low",
            tags="architecture, v2.5, currency",
        )
    )

    # 2. Get by ID
    fetched = repo.get(bug_item.id)
    assert fetched is not None
    assert fetched.title == bug_item.title

    # 3. List with filters
    bugs = repo.list(category="bug")
    assert len(bugs) == 1
    assert bugs[0].id == bug_item.id

    high_pri = repo.list(priority="high")
    assert len(high_pri) == 1
    assert high_pri[0].id == bug_item.id

    tagged_sorting = repo.list(tag="sorting")
    assert len(tagged_sorting) == 1
    assert tagged_sorting[0].id == bug_item.id

    # 4. Update status & resolution note
    updated = repo.update(
        bug_item.id,
        FeedbackUpdate(
            status="resolved",
            resolution_note="Fixed arrow state toggle logic in app.js.",
            priority="critical",
        ),
    )
    assert updated is not None
    assert updated.status == "resolved"
    assert updated.resolution_note == "Fixed arrow state toggle logic in app.js."
    assert updated.priority == "critical"

    # 5. Consolidation report
    report = repo.consolidate()
    assert report["total_count"] == 4
    assert report["category_counts"]["bug"] == 1
    assert report["category_counts"]["feature"] == 1
    assert report["category_counts"]["strategy"] == 1
    assert report["category_counts"]["plan"] == 1
    assert report["status_counts"]["resolved"] == 1
    # Bug was resolved, so active_bugs should be empty
    assert len(report["active_bugs"]) == 0
    assert len(report["feature_backlog"]) == 1
    assert len(report["strategies_and_ideas"]) == 1
    assert len(report["future_plans"]) == 1
    assert "Consolidated feedback database contains 4 record(s)" in report["executive_summary"]

    # 6. Delete
    deleted = repo.delete(plan_item.id)
    assert deleted is True
    assert repo.get(plan_item.id) is None
    assert len(repo.list()) == 3


def test_feedback_api_endpoints(tmp_path: Path) -> None:
    settings = Settings(database_path=tmp_path / "api_feedback.sqlite3")
    app = create_app(settings, seed_demo=False)

    with TestClient(app) as client:
        # 1. Create feedback via POST
        res = client.post(
            "/api/feedback",
            json={
                "category": "bug",
                "title": "Dark mode contrast on badge",
                "description": "Risk pill contrast too low in dark theme.",
                "source": "ui",
                "endpoint": "/static/styles.css",
                "priority": "high",
                "tags": "ui, theme, css",
                "metadata": {"element": ".metric-badge"},
            },
        )
        assert res.status_code == 201
        data = res.json()
        item_id = data["id"]
        assert data["category"] == "bug"
        assert data["status"] == "open"
        assert data["priority"] == "high"

        # 2. Query list
        res_list = client.get("/api/feedback?category=bug")
        assert res_list.status_code == 200
        items = res_list.json()
        assert len(items) == 1
        assert items[0]["id"] == item_id

        # 3. Consolidated summary
        res_summary = client.get("/api/feedback/summary/consolidated")
        assert res_summary.status_code == 200
        summary = res_summary.json()
        assert summary["total_count"] == 1
        assert len(summary["active_bugs"]) == 1

        # 4. Get by ID
        res_get = client.get(f"/api/feedback/{item_id}")
        assert res_get.status_code == 200
        assert res_get.json()["title"] == "Dark mode contrast on badge"

        # 5. Patch feedback
        res_patch = client.patch(
            f"/api/feedback/{item_id}",
            json={
                "status": "in_progress",
                "resolution_note": "Investigating hex token in styles.css",
            },
        )
        assert res_patch.status_code == 200
        assert res_patch.json()["status"] == "in_progress"

        # 6. Delete feedback
        res_del = client.delete(f"/api/feedback/{item_id}")
        assert res_del.status_code == 204

        # 7. Check 404 after deletion
        res_404 = client.get(f"/api/feedback/{item_id}")
        assert res_404.status_code == 404
