"""Result microservice: reads aggregated votes from PostgreSQL."""
import os

from flask import Flask, Response, jsonify, render_template
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, generate_latest
import psycopg2

OPTIONS = {"A": "Cats", "B": "Dogs", "C": "Birds"}

REQUESTS = Counter("result_requests_total", "Total result page requests")
VOTE_TOTAL = Gauge("result_votes_total", "Total votes stored in PostgreSQL")


def create_app(conn_factory=None):
    app = Flask(__name__)
    app.config["CONN_FACTORY"] = conn_factory
    app.config["APP_VERSION"] = os.getenv("APP_VERSION", "1.0.0")

    def default_conn_factory():
        return psycopg2.connect(
            host=os.getenv("POSTGRES_HOST", "postgres"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            user=os.getenv("POSTGRES_USER", "postgres"),
            password=os.getenv("POSTGRES_PASSWORD", "postgres"),
            dbname=os.getenv("POSTGRES_DB", "votes"),
        )

    def tallies():
        factory = app.config["CONN_FACTORY"] or default_conn_factory
        conn = factory()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT vote, COUNT(*) FROM votes GROUP BY vote")
                rows = dict(cur.fetchall())
        finally:
            conn.close()
        counts = {code: int(rows.get(code, 0)) for code in OPTIONS}
        VOTE_TOTAL.set(sum(counts.values()))
        return counts

    @app.route("/", methods=["GET"])
    def index():
        REQUESTS.inc()
        counts = tallies()
        total = sum(counts.values())
        results = [
            {
                "code": code,
                "label": label,
                "count": counts[code],
                "pct": round(100.0 * counts[code] / total, 1) if total else 0.0,
            }
            for code, label in OPTIONS.items()
        ]
        return render_template(
            "index.html", results=results, total=total, version=app.config["APP_VERSION"]
        )

    @app.route("/api/results", methods=["GET"])
    def api_results():
        counts = tallies()
        return jsonify({"total": sum(counts.values()), "counts": counts})

    @app.route("/health", methods=["GET"])
    def health():
        try:
            tallies()
            return "ok", 200
        except Exception as exc:  # pragma: no cover - integration path
            return f"unhealthy: {exc}", 503

    @app.route("/metrics", methods=["GET"])
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.getenv("PORT", "80")))
