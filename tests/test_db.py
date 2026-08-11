import sqlite3

from src.db import init_db


def test_init_db_enables_wal_mode(tmp_path):
    db_path = str(tmp_path / "test.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.close()
    assert mode.lower() == "wal"


def test_init_db_uses_connect_timeout(tmp_path, monkeypatch):
    import src.db as db_module

    real_connect = db_module.sqlite3.connect
    calls = []

    def spy_connect(*args, **kwargs):
        calls.append(kwargs)
        return real_connect(*args, **kwargs)

    monkeypatch.setattr(db_module.sqlite3, "connect", spy_connect)
    db_path = str(tmp_path / "test2.db")

    init_db(db_path)

    assert calls[0].get("timeout") == 10


def test_init_db_creates_site_schedules_table(tmp_path):
    db_path = str(tmp_path / "test3.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "site_schedules" in tables


def test_init_db_creates_keyword_ranks_table(tmp_path):
    db_path = str(tmp_path / "test4.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_ranks" in tables


def test_init_db_creates_keyword_gaps_table(tmp_path):
    db_path = str(tmp_path / "test5.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_gaps" in tables


def test_init_db_creates_keyword_ideas_table(tmp_path):
    db_path = str(tmp_path / "test_keyword_ideas.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "keyword_ideas" in tables


def test_init_db_creates_backlink_snapshots_table(tmp_path):
    db_path = str(tmp_path / "test6.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "backlink_snapshots" in tables


def test_init_db_creates_adhoc_runs_table(tmp_path):
    db_path = str(tmp_path / "test7.db")
    init_db(db_path)
    conn = sqlite3.connect(db_path)
    tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert "adhoc_runs" in tables
