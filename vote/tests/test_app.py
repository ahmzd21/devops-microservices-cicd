import json
import pytest

from app import create_app


class FakeRedis:
    def __init__(self):
        self.items = []
        self.pings = 0

    def rpush(self, key, value):
        self.items.append((key, json.loads(value)))
        return len(self.items)

    def ping(self):
        self.pings += 1
        return True


@pytest.fixture
def client():
    fake = FakeRedis()
    app = create_app(redis_client=fake)
    app.config["TESTING"] = True
    return app.test_client(), fake


def test_index_lists_all_options(client):
    c, _ = client
    resp = c.get("/")
    assert resp.status_code == 200
    assert b"Cats" in resp.data and b"Dogs" in resp.data and b"Birds" in resp.data


def test_cast_valid_vote_stores_in_redis(client):
    c, fake = client
    resp = c.post("/vote", data={"vote": "A"}, follow_redirects=True)
    assert resp.status_code == 200
    assert b"Vote for Cats recorded" in resp.data
    assert len(fake.items) == 1
    assert fake.items[0][0] == "votes"
    assert fake.items[0][1]["vote"] == "A"


def test_cast_vote_lowercase_is_normalized(client):
    c, fake = client
    resp = c.post("/vote", data={"vote": "c"}, follow_redirects=True)
    assert resp.status_code == 200
    assert fake.items[0][1]["vote"] == "C"


def test_invalid_vote_is_rejected(client):
    c, fake = client
    resp = c.post("/vote", data={"vote": "Z"}, follow_redirects=True)
    assert resp.status_code == 400
    assert b"Invalid choice" in resp.data
    assert fake.items == []


def test_health_and_metrics(client):
    c, fake = client
    assert c.get("/health").status_code == 200
    assert fake.pings == 1
    metrics = c.get("/metrics")
    assert metrics.status_code == 200
    assert b"app_requests_total" in metrics.data
