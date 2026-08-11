import pytest

from src.db import init_db
from web.backend.flowb_queries import (
    get_latest_snapshot,
    persist_backlinks_summary,
    persist_keyword_gap,
    persist_keyword_ideas,
    persist_rank_tracking,
)


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "audit_history.db")
    init_db(path)
    return path


def test_get_latest_snapshot_empty_when_nothing_persisted(db_path):
    snapshot = get_latest_snapshot(db_path, "example.com")
    assert snapshot == {
        "rank_tracking": None, "keyword_gap": None, "backlinks": None,
        "keyword_ideas": None, "last_checked_at": None,
    }


def test_persist_and_read_rank_tracking(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "widgets", "position": 3}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] == [{"keyword": "widgets", "position": 3}]
    assert snapshot["last_checked_at"] == "2026-08-09T10:00:00"


def test_persist_and_read_keyword_gap(db_path):
    persist_keyword_gap(
        db_path, "example.com",
        [{"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_gap"] == [
        {"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}
    ]


def test_persist_and_read_backlinks_summary(db_path):
    persist_backlinks_summary(db_path, "example.com", {"referring_domains": 10, "total_backlinks": 200}, "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["backlinks"] == {"referring_domains": 10, "total_backlinks": 200, "checked_at": "2026-08-09T10:00:00"}


def test_get_latest_snapshot_only_returns_most_recent_run(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "old", "position": 9}], "2026-08-01T10:00:00")
    persist_rank_tracking(db_path, "example.com", [{"keyword": "new", "position": 1}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] == [{"keyword": "new", "position": 1}]


def test_get_latest_snapshot_scoped_to_domain(db_path):
    persist_rank_tracking(db_path, "other.com", [{"keyword": "widgets", "position": 3}], "2026-08-09T10:00:00")

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["rank_tracking"] is None


def test_get_latest_snapshot_only_returns_most_recent_run_for_keyword_gap(db_path):
    persist_keyword_gap(
        db_path, "example.com",
        [{"competitor_domain": "old.com", "keyword": "widgets", "competitor_position": 9}],
        "2026-08-01T10:00:00",
    )
    persist_keyword_gap(
        db_path, "example.com",
        [{"competitor_domain": "new.com", "keyword": "widgets", "competitor_position": 1}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_gap"] == [
        {"competitor_domain": "new.com", "keyword": "widgets", "competitor_position": 1}
    ]


def test_get_latest_snapshot_scoped_to_domain_for_keyword_gap(db_path):
    persist_keyword_gap(
        db_path, "other.com",
        [{"competitor_domain": "competitor.com", "keyword": "widgets", "competitor_position": 3}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_gap"] is None


def test_persist_and_read_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] == [
        {"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}
    ]


def test_get_latest_snapshot_only_returns_most_recent_run_for_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "old idea", "search_volume": 10, "competition_level": "LOW"}],
        "2026-08-01T10:00:00",
    )
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "new idea", "search_volume": 500, "competition_level": "HIGH"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] == [
        {"keyword": "new idea", "search_volume": 500, "competition_level": "HIGH"}
    ]


def test_get_latest_snapshot_scoped_to_domain_for_keyword_ideas(db_path):
    persist_keyword_ideas(
        db_path, "other.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T10:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["keyword_ideas"] is None


def test_get_latest_snapshot_last_checked_at_is_max_across_all_types(db_path):
    persist_rank_tracking(db_path, "example.com", [{"keyword": "old", "position": 5}], "2026-08-01T00:00:00")
    persist_backlinks_summary(db_path, "example.com", {"referring_domains": 1, "total_backlinks": 2}, "2026-08-05T00:00:00")
    persist_keyword_ideas(
        db_path, "example.com",
        [{"keyword": "widget repair", "search_volume": 320, "competition_level": "LOW"}],
        "2026-08-09T00:00:00",
    )

    snapshot = get_latest_snapshot(db_path, "example.com")

    assert snapshot["last_checked_at"] == "2026-08-09T00:00:00"
