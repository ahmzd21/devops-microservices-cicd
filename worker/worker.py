"""Worker microservice: moves votes from Redis into PostgreSQL."""
import json
import logging
import os
import time

import psycopg2
import redis
from prometheus_client import Counter, start_http_server

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("worker")

PROCESSED = Counter("worker_votes_processed_total", "Votes written to PostgreSQL")
ERRORS = Counter("worker_errors_total", "Vote processing errors")
VALID_CHOICES = {"A", "B", "C"}


def get_redis():
    return redis.Redis(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=5,
    )


def get_db():
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "postgres"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.getenv("POSTGRES_PASSWORD", "postgres"),
        dbname=os.getenv("POSTGRES_DB", "votes"),
    )


def init_db(conn):
    with conn.cursor() as cur:
        cur.execute(
            "CREATE TABLE IF NOT EXISTS votes ("
            "id SERIAL PRIMARY KEY, vote VARCHAR(10) NOT NULL, "
            "created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
        )
    conn.commit()


def parse_vote(raw):
    data = json.loads(raw)
    choice = str(data.get("vote", "")).strip().upper()
    if choice not in VALID_CHOICES:
        raise ValueError(f"Invalid vote choice: {choice}")
    return choice


def write_vote(conn, choice):
    with conn.cursor() as cur:
        cur.execute("INSERT INTO votes (vote) VALUES (%s)", (choice,))
    conn.commit()


def process_once(r, conn):
    """Pop one vote from Redis and persist it. Re-queue on failure."""
    item = r.blpop("votes", timeout=5)
    if item is None:
        return None
    _, raw = item
    try:
        choice = parse_vote(raw)
        write_vote(conn, choice)
        PROCESSED.inc()
        return choice
    except Exception as exc:
        ERRORS.inc()
        log.error("Failed to process vote %s: %s", raw, exc)
        r.lpush("votes", raw)
        raise


def main():
    start_http_server(9090)
    while True:
        r = None
        conn = None
        try:
            r = get_redis()
            conn = get_db()
            init_db(conn)
            log.info("Worker connected to Redis and PostgreSQL")
            while True:
                try:
                    process_once(r, conn)
                except Exception:
                    time.sleep(1)
                    if conn.closed:
                        conn = get_db()
        except Exception as exc:
            log.warning("Dependency unavailable (%s); retrying in 3s", exc)
            time.sleep(3)
        finally:
            for obj in (conn, r):
                try:
                    if obj is not None:
                        obj.close()
                except Exception:
                    pass


if __name__ == "__main__":
    main()
