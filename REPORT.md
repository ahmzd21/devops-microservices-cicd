# Lab Project Report — Automated, Scalable, and Resilient Microservices Deployment and Monitoring

**Course:** CSC336 – Parallel and Distributed Computing (DevOps), COMSATS University Islamabad
**Student:** ahmzd21
**Repository:** https://github.com/ahmzd21/devops-microservices-cicd.git
**DockerHub:** https://hub.docker.com/u/ahmzd21 (`ahmzd21/vote`, `ahmzd21/worker`, `ahmzd21/result`)

---

## 1. Description and Architecture of the Selected Microservices-Based Application

The application follows the architecture of Docker's **example-voting-app** sample, implemented in Python/Flask so that every microservice can be unit-tested with `pytest` and expose Prometheus metrics on `/metrics`. It consists of **three interdependent microservices**, a message queue, and a relational database:

| Component | Technology | Responsibility | Dependencies |
| --- | --- | --- | --- |
| `vote` | Python 3.12 / Flask | Web UI to cast votes (A=Cats, B=Dogs, C=Birds); publishes votes to Redis; links to `result`; exposes `/health` and `/metrics` | Redis |
| `worker` | Python 3.12 | Pops votes from Redis (`BLPOP`), validates them, writes to PostgreSQL; re-queues on DB failure; exposes `/metrics` on 9090 | Redis, PostgreSQL |
| `result` | Python 3.12 / Flask | Aggregates votes from PostgreSQL and displays live percentages; `/api/results`, `/health`, `/metrics` | PostgreSQL |
| `redis` | `redis:7-alpine` | Asynchronous vote queue between `vote` and `worker` | — |
| `postgres` | `postgres:16-alpine` | Persistent vote storage (backed by PV/PVC) | — |

**Request flow:** `Browser → vote (NodePort 30080) → Redis → worker → PostgreSQL → result (NodePort 30081) → Browser`.

The services communicate exclusively over Kubernetes Service DNS names (`redis`, `postgres`, `result`), and `worker` creates the `votes` table on startup with `CREATE TABLE IF NOT EXISTS` while an init ConfigMap also provides `init.sql`.

![Vote UI](screenshots/01-vote-ui.png)
*Figure 1: Vote microservice UI showing the three voting options.*

![Result UI](screenshots/02-result-ui.png)
*Figure 2: Result microservice UI with live vote counts and percentages.*

---

## 2. Description of the Cloud Infrastructure and Tools Used

| Tool | Version / Configuration | Purpose |
| --- | --- | --- |
| AWS EC2 | Ubuntu 26.04.1 LTS, 2 vCPU, 7.6 GiB RAM, 30 GiB gp3 root EBS, 2 GiB swap, public IP `51.20.126.220` | Host for Jenkins, Docker and Minikube |
| Security Group | Inbound 22, 80, 443, 8080 (Jenkins/webhook), 30080/30081 (apps), 30300 (Grafana) | Network access |
| Jenkins | LTS 2.580.3 (WAR), systemd service, plugins: git, workflow-aggregator, docker-workflow, junit, htmlpublisher, credentials-binding, github | CI/CD automation |
| GitHub | `ahmzd21/devops-microservices-cicd`, `main` branch, webhook `http://51.20.126.220:8080/github-webhook/` | Source control and webhook trigger |
| Docker / Compose | Docker 29.10.2 + Compose v5.8.1 | Build agents, functional-test stack, runtime |
| DockerHub | `ahmzd21/vote`, `ahmzd21/worker`, `ahmzd21/result` (tags `${BUILD_NUMBER}` and `latest`) | Container image registry |
| Minikube | v1.39.0, Docker driver, Kubernetes v1.37.0, 2 CPUs / 4 GiB RAM, `metrics-server` addon | Local Kubernetes cluster on EC2 |
| Helm | v3.22.2, `kube-prometheus-stack` chart 75.18.1 | Prometheus + Grafana deployment |
| Prometheus / Grafana | Prometheus Operator v0.83.0, Grafana 12.1.0 | Metrics collection and dashboards |
| Locust | v2.48.0 | Normal and increased workload generation |
| Selenium | standalone-chrome 131.0 | Functional browser tests |

Host port-forwards (`kubectl port-forward --address 0.0.0.0` via systemd units `pf-vote`, `pf-result`, `pf-grafana`) expose the Minikube services on the EC2 public IP; Jenkins and Locust target Minikube's NodePort IP (`minikube ip` = `192.168.49.2`) for high-concurrency traffic.

---

## 3. Detailed Implementation Steps (with Screenshots)

1. **EC2 bootstrap:** `chmod 600 lab-final.pem`, SSH into `ubuntu@51.20.126.220`, grew root partition from 8 GiB to 30 GiB (`growpart` + `resize2fs`), added 2 GiB swap, installed Java 21, Jenkins LTS WAR with pre-downloaded plugins, Docker, kubectl, Minikube, Helm, Python venv, Chrome/ChromeDriver toolchain.
2. **Cluster start:** `minikube start --driver=docker --cpus=2 --memory=4096 --disk-size=20g --force` and `minikube addons enable metrics-server`.
3. **Jenkins configuration:** Created pipeline job `devops-microservices-cicd` pointing to the GitHub repo (`main`, `Jenkinsfile`), enabled `GitHubPushTrigger`, added DockerHub username/password credential `dockerhub-ahmzd21`, and added the GitHub webhook in repository settings.
4. **Pipeline execution:** Webhook pushes automatically trigger builds. Build **#6** and **#9** completed all 9 stages successfully (build #6 result `SUCCESS`, including the delayed cleanup stage).

![Jenkins job](screenshots/04-jenkins-build.png)
*Figure 3: Jenkins job builds, test result trend (21 tests), archived Locust HTML/CSV reports, and Selenium HTML report link.*

![Grafana dashboard](screenshots/03-grafana-dashboard.png)
*Figure 4: Custom Grafana dashboard "DevOps Voting App – Kubernetes & Application Metrics" rendering live pod CPU, memory, replicas, restarts, scrape availability and throughput.*

---

## 4. Jenkins Pipeline Script and Stage Explanation

Full script: [`Jenkinsfile`](Jenkinsfile). Parameters: `IMAGE_TAG` (defaults to `BUILD_NUMBER`), `CLEANUP_DELAY_MINUTES` (default 30), `SKIP_CLEANUP` (default false).

| Stage | Implementation | Failure handling |
| --- | --- | --- |
| **1. Code Fetch** | `checkout scm`; echoes `GIT_URL`, `GIT_BRANCH`, `GIT_COMMIT`; prints `git status` and `git log -1` | `checkout scm` fails the build |
| **2. Code Build** | Runs `python:3.12-slim` Docker containers per service (`vote`, `worker`, `result`) to `pip install -r requirements.txt` into `/tmp/deps` and `python -m compileall` | `set -e`; later stages skipped |
| **3. Unit Testing** | `pytest` per microservice inside the same Docker image, `--junitxml=reports/unit/<svc>.xml`; `junit 'reports/unit/*.xml'` publishes results | Non-zero pytest exit stops pipeline |
| **4. Docker Image Creation & DockerHub Push** | `withCredentials` for `dockerhub-ahmzd21`, `docker login --password-stdin`, `docker build -t <user>/<svc>:${IMAGE_TAG}`, tag `latest`, push both | Credential/build/push errors stop pipeline |
| **5. Functional Testing (Selenium)** | `docker compose -p lab-functional up -d redis postgres vote worker result selenium`; waits for `/health`; runs pytest-selenium against `selenium/standalone-chrome`; publishes JUnit + HTML report and archives failure screenshots; `post { always { docker compose down } }` | Test failures stop pipeline |
| **6. Kubernetes Deployment (Minikube)** | Applies all `k8s/*.yaml`, sets image tags via `kubectl set image`, enables `metrics-server`, waits for all rollouts, verifies `/health` on `$(minikube ip)` | Rollout timeout stops pipeline |
| **7. Prometheus & Grafana Monitoring** | Installs/upgrade `kube-prometheus-stack` 75.18.1 via Helm with `monitoring/values.yaml`, applies Grafana dashboard ConfigMap, waits for Grafana rollout | Helm failure stops pipeline |
| **8. Workload Generation & Scaling Verification** | Locust normal load (10 users, 30 s) then increased load (80 users, 90 s) against `http://$(minikube ip):30080`, prints HPA state before/after, `kubectl top pods`, `/api/results`; archives HTML/CSV reports | Locust/curl failure stops pipeline |
| **9. Cleanup** | Configurable `sleep` (default 30 min), then `kubectl delete -f k8s/`, PV/PVC cleanup, `helm uninstall kube-prometheus-stack`, `docker compose down`, stops/removes app containers and `rmi` local app images | Runs only if earlier stages succeeded |

---

## 5. Dockerfiles for the Individual Microservices

All three Dockerfiles use `python:3.12-slim`, install `requirements.txt`, copy source and tests, and launch the service:

- [`vote/Dockerfile`](vote/Dockerfile): `EXPOSE 80`, `CMD ["python", "app.py"]`
- [`worker/Dockerfile`](worker/Dockerfile): `EXPOSE 9090`, `CMD ["python", "worker.py"]`
- [`result/Dockerfile`](result/Dockerfile): `EXPOSE 80`, `CMD ["python", "app.py"]`

```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
COPY templates/ templates/
COPY tests/ tests/
ENV PORT=80 PYTHONUNBUFFERED=1
EXPOSE 80
CMD ["python", "app.py"]
```

Images are published as `ahmzd21/vote:<BUILD_NUMBER>`, `ahmzd21/worker:<BUILD_NUMBER>`, `ahmzd21/result:<BUILD_NUMBER>` and `:latest`.

---

## 6. Kubernetes Manifests (Deployment, Service, PV, PVC, HPA)

| File | Resources |
| --- | --- |
| [`k8s/namespace.yaml`](k8s/namespace.yaml) | Namespace `voting-app` |
| [`k8s/pv-pvc.yaml`](k8s/pv-pvc.yaml) | `PersistentVolume` `postgres-pv` (1 Gi, `hostPath: /mnt/data/postgres`, `Retain`) and `PersistentVolumeClaim` `postgres-pvc` bound explicitly via `volumeName` |
| [`k8s/redis.yaml`](k8s/redis.yaml) | `redis` Deployment + ClusterIP Service (6379), readiness probe `redis-cli ping`, CPU 20m/100m, memory 32Mi/64Mi |
| [`k8s/postgres.yaml`](k8s/postgres.yaml) | `postgres-init` ConfigMap (`init.sql`), `postgres` Deployment with `postgres-pvc` + init script mount, ClusterIP Service (5432), CPU 50m/250m, memory 128Mi/256Mi |
| [`k8s/vote.yaml`](k8s/vote.yaml) | `vote` Deployment (2 replicas, `RollingUpdate maxSurge: 1 maxUnavailable: 0`, CPU 100m/500m, memory 128Mi/256Mi, `/health` probes, Prometheus scrape annotations) + NodePort Service `30080` |
| [`k8s/worker.yaml`](k8s/worker.yaml) | `worker` Deployment (1 replica, CPU 50m/250m, memory 96Mi/192Mi, `/metrics` liveness probe on 9090, scrape annotations) |
| [`k8s/result.yaml`](k8s/result.yaml) | `result` Deployment (1 replica, CPU 50m/250m, memory 96Mi/192Mi, `/health` probes, scrape annotations) + NodePort Service `30081` |
| [`k8s/hpa.yaml`](k8s/hpa.yaml) | `HorizontalPodAutoscaler` `vote-hpa`: `minReplicas: 2`, `maxReplicas: 8`, CPU `averageUtilization: 50`, fast scale-up (100% or 4 pods per 15 s), 60 s scale-down stabilization |

---

## 7. Prometheus Configuration and Grafana Dashboard

- [`monitoring/values.yaml`](monitoring/values.yaml): Deploys `kube-prometheus-stack` 75.18.1 with Prometheus 2h retention, `additionalScrapeConfigs` job `kubernetes-pods-annotated` (discovers pods with `prometheus.io/scrape: "true"` and reads `prometheus.io/port` and `prometheus.io/path`), Grafana NodePort `30300` with `admin/admin`.
- [`monitoring/grafana-dashboard-configmap.yaml`](monitoring/grafana-dashboard-configmap.yaml): ConfigMap labelled `grafana_dashboard: "1"` auto-provisioned by the Grafana sidecar. Equivalent standalone JSON: [`monitoring/grafana-dashboard.json`](monitoring/grafana-dashboard.json).
- Dashboard panels: **Pod CPU Usage**, **Pod Memory Working Set**, **Running Application Replicas** (available + HPA desired), **Container Restarts (15m)**, **Pod Scrape Availability (`up`)**, **Application Request Throughput**, **Vote Request p95 Latency**, **Votes Persisted in PostgreSQL**.

Verified Prometheus targets: `up{namespace="voting-app"}` = `1` for `vote` (port 80), `worker` (9090), `result` (80). Grafana dashboard is shown in Figure 4.

---

## 8. Experimental Results: Workload Generation, Horizontal Scaling, Fault Recovery, Rolling Update

Load generation used [`tests/locustfile.py`](tests/locustfile.py) (`VotingUser`: POST `/vote`, GET `/`, GET `/health`) and [`scripts/experiments.sh`](scripts/experiments.sh) for manual verification. Full Jenkins console: [`experiments/build6-console.log`](experiments/build6-console.log).

### 8.1 Normal vs. Increased Workload and HPA Scaling

| Metric | Normal load (10 users, 30 s) | Increased load (80 users, 90 s) |
| --- | --- | --- |
| Total requests | 302 | 7,677 |
| Failed requests | 0 (0.00%) | 0 (0.00%) |
| Throughput | 10.18 req/s | 85.60 req/s |
| Average response time | 10 ms | 6 ms |
| p95 response time | 10 ms | 14 ms |
| HPA target / replicas | `<unknown>` (metrics warm-up) / **2** | **77% / 50%** → **4 replicas** |
| Vote pod CPU | — | 70 m and 85 m (of 100 m request) |
| Vote pod memory | — | ~30 Mi each (of 128 Mi request) |

Under increased load, CPU crossed the 50% target and `vote-hpa` scaled `vote` from 2 to 4 replicas (max 8). After scaling, per-pod CPU dropped and throughput rose ~8.4× with 0% failures and stable latency (~6 ms average). Total votes persisted in PostgreSQL reached 4,639 at the end of the pipeline load stage and 9,027 after manual experiments.

### 8.2 Fault Tolerance and Recovery

Force-deleted a running `vote` pod (`kubectl delete pod vote-597545774-cv75l --grace-period=0 --force`):

- After 20 s, a replacement pod `vote-597545774-pcl8c` was `1/1 Running` alongside the surviving pod.
- `GET /health` returned `ok`; `GET /api/results` returned `{"total":9027,...}` — no loss of availability or persisted votes.

### 8.3 Rolling Update

Updated `APP_VERSION` to `2.0.0` for `vote` and `result` with `maxUnavailable: 0` / `maxSurge: 1`:

- `kubectl rollout status` completed successfully for both deployments.
- 10 consecutive health checks during/after the rollout all returned `ok`.
- UI footers reported `vote service v2.0.0` and `result service v2.0.0`.

Raw command output: [`experiments/experiments.txt`](experiments/experiments.txt).

---

## 9. Analysis of Identified Problems, Corrective Actions, and Impact

| # | Problem | Root cause | Corrective action & impact |
| --- | --- | --- | --- |
| 1 | Root EBS volume filled to 99% during Minikube base image download | 8 GiB default root; Minikube/kicbase + images need ~10–15 GiB | Expanded EBS to 30 GiB in AWS console and ran `growpart /dev/nvme0n1 1` + `resize2fs`; freed 22 GiB, cluster started cleanly |
| 2 | Jenkins plugin manager 404 | `--plugins` comma-separated string treated as one plugin name | Passed space-separated plugin list; 146 plugins installed |
| 3 | `vote`/`result` pods failed `/health` (503), blocking rollout | Kubernetes injects `REDIS_PORT=tcp://...` and `POSTGRES_PORT=tcp://...` service env vars, overriding `int(os.getenv("REDIS_PORT"))` | Removed `*_PORT` env reads and used fixed 6379/5432 ports; all pods became Ready |
| 4 | DockerHub push denied (`insufficient_scope`) on EC2 | Stale Docker login state after `docker logout` in an earlier pipeline run | Re-ran `docker login --password-stdin` on EC2; pushes succeeded |
| 5 | Functional stage port conflict on 30081 | Host Kubernetes port-forward occupied 30081 | Moved compose host ports to 31080/31081 and updated stage 5 health checks; Selenium stage passes 6/6 |
| 6 | kubectl port-forward dropped connections under 80-user Locust load | Single-connection port-forward bottleneck | Jenkins/Locust now use `$(minikube ip):30080` directly; high-load test dropped from 54 failures to **0 failures** |
| 7 | Locust `follow_redirects` TypeError and missing `locust` binary | Removed kwarg in Locust 2.48; `--target /tmp/deps` does not put console scripts on PATH | Removed kwarg and used `python -m locust`; 7,677 requests succeeded |
| 8 | Grafana 13 crash-looped / "No data" panels | Latest chart 96 pulled Grafana 13 (`distroless`) needing >256 MiB, and left an incompatible v3.17 Prometheus CR with finalizers | Pinned chart 75.18.1, raised Grafana limit to 512 MiB, cleared stuck Prometheus CR finalizer; Prometheus v3.5 and Grafana 12 now healthy with live dashboard data |
| 9 | Monitoring namespace stuck `Terminating` after cleanup | Prometheus Operator `status-cleanup` finalizer on Prometheus CR | Cleanup now runs `helm uninstall` + deletes dashboard ConfigMap without deleting the `monitoring` namespace; subsequent builds reinstall cleanly |

**Performance impact:** After fixes, the pipeline achieved 21/21 passing tests (15 unit + 6 Selenium), zero failed load-test requests, successful HPA scale-out, automatic pod replacement, and zero-downtime rolling updates.

---

## 10. GitHub Repository Link and DockerHub Image References

- **GitHub repository:** https://github.com/ahmzd21/devops-microservices-cicd.git (branch `main`, Jenkins webhook enabled)
- **DockerHub profile:** https://hub.docker.com/u/ahmzd21
- **Images:**
  - `ahmzd21/vote:6` / `ahmzd21/vote:latest`
  - `ahmzd21/worker:6` / `ahmzd21/worker:latest`
  - `ahmzd21/result:6` / `ahmzd21/result:latest`
  - (Build #9 also pushed `ahmzd21/<service>:9` and refreshed `:latest`)
- **Live endpoints:** Jenkins `http://51.20.126.220:8080`, Vote `http://51.20.126.220:30080`, Result `http://51.20.126.220:30081`, Grafana `http://51.20.126.220:30300` (`admin`/`admin`) — available while the deployed application/monitoring stack is running.
