from core.db import get_db_client


def test_fetch_returns_columns_and_rows():
    client = get_db_client()

    cols, rows = client.fetch("SELECT 1 AS one, 'x' AS letter")

    assert cols == ["one", "letter"]
    assert rows == [(1, "x")]


def test_execute_runs_ddl_and_dml():
    client = get_db_client()

    client.execute("CREATE TABLE IF NOT EXISTS phase0_smoke_test (id INT)")
    rowcount = client.execute("INSERT INTO phase0_smoke_test (id) VALUES (%s)", [42])
    cols, rows = client.fetch("SELECT id FROM phase0_smoke_test")
    client.execute("DROP TABLE phase0_smoke_test")

    assert rowcount == 1
    assert cols == ["id"]
    assert (42,) in rows
