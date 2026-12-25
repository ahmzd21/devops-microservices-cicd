"""Vote microservice: web UI for casting votes into Redis."""
import json
import os
import time

from flask import Flask, Response, flash, redirect, render_template, request, url_for
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
import redis

OPTIONS = {"A": "Cats", "B": "Dogs", "C": "Birds"}

REQUESTS = Counter(
    "app_requests_total", "Total HTTP requests", ["method", "endpoint", "status"]
)
VOTES = Counter("app_votes_total", "Total votes accepted", ["choice"])
LATENCY = Histogram("app_request_duration_seconds", "Request duration", ["endpoint"])


def create_app(redis_client=None):
    app = Flask(__name__)
    app.secret_key = os.getenv("FLASK_SECRET", "devops-lab-secret")
    app.config["REDIS_CLIENT"] = redis_client
    app.config["APP_VERSION"] = os.getenv("APP_VERSION", "1.0.0")

    def get_redis():
        if app.config["REDIS_CLIENT"] is None:
            app.config["REDIS_CLIENT"] = redis.Redis(
                host=os.getenv("REDIS_HOST", "redis"),
                port=int(os.getenv("REDIS_PORT", "6379")),
                decode_responses=True,
                socket_connect_timeout=3,
            )
        return app.config["REDIS_CLIENT"]

    @app.before_request
    def _start_timer():
        request._start_time = time.time()

    @app.after_request
    def _record_metrics(response):
        endpoint = request.endpoint or "unknown"
        REQUESTS.labels(request.method, endpoint, str(response.status_code)).inc()
        LATENCY.labels(endpoint).observe(
            time.time() - getattr(request, "_start_time", time.time())
        )
        return response

    @app.route("/", methods=["GET"])
    def index():
        return render_template(
            "index.html", options=OPTIONS, version=app.config["APP_VERSION"]
        )

    @app.route("/result")
    def results_link():
        return redirect(os.getenv("RESULT_URL", "http://result:80"), code=302)

    @app.route("/vote", methods=["POST"])
    def cast_vote():
        choice = (request.form.get("vote") or "").strip().upper()
        if choice not in OPTIONS:
            flash("Invalid choice. Please select Cats, Dogs, or Birds.", "error")
            return (
                render_template(
                    "index.html", options=OPTIONS, version=app.config["APP_VERSION"]
                ),
                400,
            )
        get_redis().rpush("votes", json.dumps({"vote": choice, "ts": time.time()}))
        VOTES.labels(choice).inc()
        flash(f"Vote for {OPTIONS[choice]} recorded!", "success")
        return redirect(url_for("index"))

    @app.route("/health")
    def health():
        try:
            get_redis().ping()
            return "ok", 200
        except Exception as exc:  # pragma: no cover - exercised in integration
            return f"unhealthy: {exc}", 503

    @app.route("/metrics")
    def metrics():
        return Response(generate_latest(), mimetype=CONTENT_TYPE_LATEST)

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=int(os.getenv("PORT", "80")))
