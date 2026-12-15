from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from server import main
from server.main import app

client = TestClient(app)


def _row(**fields) -> list[dict]:
    return [{"field": k, "value": str(v)} for k, v in fields.items()]


def _tokens(**extra) -> list[dict]:
    base = dict(
        input_tok=1_000_000,
        output_tok=100_000,
        cache_read_tok=0,
        cache_write_tok=0,
        web_searches=10,
    )
    base.update(extra)
    return _row(**base)


def test_cost_includes_tokens_and_web_searches() -> None:
    token_cost, search_cost = main._cost(_tokens())
    assert token_cost == 3.0 + 1.5  # 1M input @ $3, 100K output @ $15/M
    assert search_cost == 0.10  # 10 searches @ $10 per 1,000


def test_admin_usage_merges_days_and_lists_top_users() -> None:
    questions = [
        _row(**{"bin(1d)": "2026-12-13 00:00:00.000", "questions": 4}),
        _row(**{"bin(1d)": "2026-12-14 00:00:00.000", "questions": 7}),
    ]
    tokens = [_tokens(**{"bin(1d)": "2026-12-14 00:00:00.000"})]
    users = [_row(user="ip:abc", fpl_team_id=123, questions=5)]
    with (
        patch.object(main.settings, "admin_password", ""),
        patch.object(main, "_run_insights_rows", AsyncMock(side_effect=[questions, tokens, users])),
    ):
        response = client.get("/admin/usage?days=7")
    assert response.status_code == 200
    body = response.json()
    assert body["daily"] == [
        {"day": "2026-12-14", "questions": 7, "web_searches": 10, "cost_usd": 4.6},
        {"day": "2026-12-13", "questions": 4, "web_searches": 0, "cost_usd": 0.0},
    ]
    assert body["top_users"] == [{"user": "ip:abc", "fpl_team_id": "123", "questions": 5}]


def test_admin_usage_503_when_a_query_fails() -> None:
    with (
        patch.object(main.settings, "admin_password", ""),
        patch.object(main, "_run_insights_rows", AsyncMock(side_effect=[[], None, []])),
    ):
        response = client.get("/admin/usage")
    assert response.status_code == 503


def test_admin_usage_requires_password() -> None:
    with patch.object(main.settings, "admin_password", "s3cret"):
        response = client.get("/admin/usage", auth=("admin", "wrong"))
    assert response.status_code == 401


def test_dashboard_reports_web_search_spend() -> None:
    first_rows = [
        _row(v=10),  # ask.start
        _row(v=0),  # ask.error
        _row(avg_ms=1000, p95_ms=2000),
        _tokens(),
        _row(v=0),
        _row(v=0),
        _row(v=3),
        _row(v=2),
        _row(v=0),
    ]
    with (
        patch.object(main.settings, "admin_password", ""),
        patch.object(main, "_run_insights_query", AsyncMock(side_effect=first_rows)),
    ):
        body = client.get("/admin/dashboard").json()
    assert body["web_searches"] == 10
    assert body["web_search_cost_usd"] == 0.1
    assert body["estimated_cost_usd"] == 4.6
    assert body["cost_per_question_usd"] == 0.46
