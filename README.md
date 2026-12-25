# DevOps Microservices CI/CD Lab Project

Automated, scalable, and resilient deployment of a microservices voting application using
Jenkins, Docker, DockerHub, Kubernetes (Minikube), Prometheus, and Grafana on AWS EC2.

## Application Architecture

Based on Docker's example-voting-app architecture, implemented in Python/Flask so all three
microservices share a single unit-test framework (`pytest`) and expose Prometheus metrics:

```
Browser ──> vote (Flask, NodePort 30080) ──> Redis ──> worker ──> PostgreSQL (PV/PVC)
                   │                                               │
                   └────────────── /result redirect ──────────────┴──> result (Flask, NodePort 30081)
```

| Service | Role | Interdependencies | Metrics port |
| --- | --- | --- | --- |
| `vote` | Web UI to cast votes (A/B/C) | Pushes to Redis; links to `result` | 80 `/metrics` |
| `worker` | Consumes Redis queue, writes to PostgreSQL | Redis + PostgreSQL | 9090 `/metrics` |
| `result` | Displays live vote tallies from PostgreSQL | PostgreSQL | 80 `/metrics` |
| `redis` | Vote queue | — | — |
| `postgres` | Persistent vote storage (PV/PVC) | — | — |

## Repository Layout

- `vote/`, `worker/`, `result/` — service source, `Dockerfile`, `requirements.txt`, `pytest` suites
- `tests/functional/` — Selenium WebDriver end-to-end tests, failure screenshots
- `tests/locustfile.py` — Locust workload for normal/increased load
- `docker-compose.yml` — local/Selenium-stage stack (also uses `selenium/standalone-chrome`)
- `k8s/` — Namespace, PV/PVC, Deployments, Services, HPA
- `monitoring/` — kube-prometheus-stack Helm values, Grafana dashboard
- `Jenkinsfile` — 9-stage declarative CI/CD pipeline

## Local Verification

```bash
for svc in vote worker result; do
  docker build -t ahmzd21/${svc}:latest ${svc}
done
docker compose -p lab-functional up -d
docker compose -p lab-functional down -v
```

## Jenkins Pipeline Stages

1. **Code Fetch** — checkout from GitHub; prints repository, branch, commit and checkout status
2. **Code Build** — installs dependencies per service inside `python:3.12-slim` Docker agent
3. **Unit Testing** — `pytest` per service, JUnit results published in Jenkins
4. **Docker Image Creation & DockerHub Push** — tagged `${BUILD_NUMBER}` and `latest`
5. **Functional Testing (Selenium)** — `selenium/standalone-chrome`, HTML + JUnit reports, screenshots on failure
6. **Kubernetes Deployment (Minikube)** — Deployments, Services, PV/PVC, HPA, rolling updates
7. **Prometheus & Grafana Monitoring** — Helm `kube-prometheus-stack` + custom dashboard
8. **Workload Generation & Scaling Verification** — Locust normal (10 users) and increased (80 users) load
9. **Cleanup** — configurable delay, then deletes app/monitoring k8s resources, containers and local app images

Parameters: `IMAGE_TAG`, `CLEANUP_DELAY_MINUTES` (default 30), `SKIP_CLEANUP`.

## Access

- Vote UI: `http://<EC2_PUBLIC_IP>:30080`
- Result UI: `http://<EC2_PUBLIC_IP>:30081`
- Jenkins: `http://<EC2_PUBLIC_IP>:8080`
- Grafana: `http://<EC2_PUBLIC_IP>:30300` (`admin` / `admin`)
