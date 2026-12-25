import json
import pytest

from worker import parse_vote, process_once, write_vote


class FakeRedis:
    def __init__(self, initial=None):
        self.queue = list(initial or [])
        self.requeued = []

    def blpop(self, key, timeout=5):
        if not self.queue:
            return None
        return (key, self.queue.pop(0))

    def lpush(self, key, value):
        self.requeued.append((key, value))
        return len(self.queue)


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.conn.executed.append((sql, params))


class FakeConn:
    def __init__(self, fail=False):
        self.executed = []
        self.commits = 0
        self.closed = False
        self.fail = fail

    def cursor(self):
        return FakeCursor(self)

    def commit(self):
        if self.fail:
            raise RuntimeError("database unavailable")
        self.commits += 1

    def close(self):
        self.closed = True


def test_parse_vote_valid():
    assert parse_vote(json.dumps({"vote": "b"})) == "B"


def test_parse_vote_rejects_invalid():
    with pytest.raises(ValueError):
        parse_vote(json.dumps({"vote": "X"}))
    with pytest.raises(ValueError):
        parse_vote("not-json")


def test_write_vote_executes_insert():
    conn = FakeConn()
    write_vote(conn, "A")
    assert "INSERT INTO votes" in conn.executed[0][0]
    assert conn.executed[0][1] == ("A",)
    assert conn.commits == 1


def test_process_once_persists_and_returns_choice():
    r = FakeRedis([json.dumps({"vote": "C"})])
    conn = FakeConn()
    assert process_once(r, conn) == "C"
    assert conn.commits == 1


def test_process_once_requeues_on_db_failure():
    raw = json.dumps({"vote": "A"})
    r = FakeRedis([raw])
    conn = FakeConn(fail=True)
    with pytest.raises(RuntimeError):
        process_once(r, conn)
    assert ("votes", raw) in r.requeued


def test_process_once_empty_queue():
    assert process_once(FakeRedis(), FakeConn()) is None
