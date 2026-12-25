"""Locust workload for normal and increased-load HPA experiments."""
import random

from locust import HttpUser, between, task


class VotingUser(HttpUser):
    wait_time = between(0.3, 1.5)

    @task(5)
    def cast_vote(self):
        choice = random.choice(["A", "B", "C"])
        with self.client.post(
            "/vote", data={"vote": choice}, catch_response=True
        ) as resp:
            if resp.status_code != 200:
                resp.failure(f"unexpected status {resp.status_code}")

    @task(3)
    def view_vote_page(self):
        self.client.get("/")

    @task(1)
    def check_health(self):
        self.client.get("/health")
