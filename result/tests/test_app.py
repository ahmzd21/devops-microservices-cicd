import pytest

from app import create_app


class FakeCursor:
    def __init__(self, rows, fail=False):
        self.rows = rows
        self.fail = fail
        self.query = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql):
        self.query = sql
        if self.fail:
            raise RuntimeError("db down")

    def fetchall(self):
        return self.rows


class FakeConn:
    def __init__(self, rows, fail=False):
        self.rows = rows
        self.fail = fail
        self.closed = False
        self.cursor_obj = FakeCursor(rows, fail)

    def cursor(self):
        return self.cursor_obj

    def close(self):
        self.closed = True


@pytest.fixture
def client():
    conn = FakeConn([("A", 3), ("B", 1)])
    app = create_app(conn_factory=lambda: conn)
    app.config["TESTING"] = True
    return app.test_client(), conn


def test_results_page_shows_counts_and_percentages(client):
    c, conn = client
    resp = c.get("/")
    assert resp.status_code == 200
    assert b"Total votes: 4" in resp.data
    assert b"Cats" in resp.data and b"75.0%" in resp.data
    assert conn.closed is True


def test_results_page_with_empty_db(client):
    c, _ = client
    app = create_app(conn_factory=lambda: FakeConn([]))
    resp = app.test_client().get("/")
    assert resp.status_code == 200
    assert b"Total votes: 0" in resp.data


def test_api_results_returns_json(client):
    c, _ = client
    data = c.get("/api/results").get_json()
    assert data["total"] == 4
    assert data["counts"] == {"A": 3, "B": 1, "C": 0}


def test_health_and_metrics(client):
    c, _ = client
    assert c.get("/health").status_code == 200
    assert b"result_requests_total" in c.get("/metrics").data
