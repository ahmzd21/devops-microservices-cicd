"""Locust workload for normal and increased-load HPA experiments."""
import random

from locust import HttpUser, between, task


class VotingUser(HttpUser):
    wait_time = between(0.3, 1.5)

    @task(5)
    def cast_vote(self):
        choice = random.choice(["A", "B", "C"])
        with self.client.post(
            "/vote", data={"vote": choice}, follow_redirects=True, catch_response=True
        ) as resp:
            if "recorded" not in resp.text:
                resp.failure("vote confirmation missing")

    @task(3)
    def view_vote_page(self):
        self.client.get("/")

    @task(1)
    def check_health(self):
        self.client.get("/health")
