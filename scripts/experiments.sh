#!/usr/bin/env bash
# Manual verification experiments: load/scaling, fault recovery, rolling update.
set -euo pipefail
NAMESPACE=voting-app
APP_HOST=${APP_HOST:-$(minikube ip)}
VOTE_URL=${VOTE_URL:-http://${APP_HOST}:30080}
RESULT_URL=${RESULT_URL:-http://${APP_HOST}:30081}
OUT=${OUT:-experiments}
LOCUST=${LOCUST:-locust}
mkdir -p "$OUT"

echo "=== Baseline ===" | tee "$OUT/summary.txt"
kubectl -n "$NAMESPACE" get hpa vote-hpa | tee "$OUT/hpa-before.txt"
kubectl -n "$NAMESPACE" get pods -l app=vote | tee "$OUT/pods-before.txt"

echo "=== Normal load (10 users, 30s) ===" | tee -a "$OUT/summary.txt"
"$LOCUST" -f tests/locustfile.py --headless --host "$VOTE_URL" \
  --users 10 --spawn-rate 2 --run-time 30s \
  --html "$OUT/locust-normal.html" --csv "$OUT/locust-normal"
kubectl -n "$NAMESPACE" get hpa vote-hpa | tee "$OUT/hpa-normal.txt"
kubectl -n "$NAMESPACE" top pods | tee "$OUT/top-normal.txt"

echo "=== Increased load (80 users, 120s) ===" | tee -a "$OUT/summary.txt"
"$LOCUST" -f tests/locustfile.py --headless --host "$VOTE_URL" \
  --users 80 --spawn-rate 10 --run-time 120s \
  --html "$OUT/locust-high.html" --csv "$OUT/locust-high"
kubectl -n "$NAMESPACE" get hpa vote-hpa | tee "$OUT/hpa-high.txt"
kubectl -n "$NAMESPACE" get pods -l app=vote | tee "$OUT/pods-high.txt"
kubectl -n "$NAMESPACE" top pods | tee "$OUT/top-high.txt"
curl -sf "$RESULT_URL/api/results" | tee "$OUT/results.json"

echo "=== Fault tolerance: force-delete a vote pod ===" | tee -a "$OUT/summary.txt"
POD=$(kubectl -n "$NAMESPACE" get pods -l app=vote -o jsonpath='{.items[0].metadata.name}')
echo "Deleting pod: $POD" | tee "$OUT/fault.txt"
kubectl -n "$NAMESPACE" delete pod "$POD" --grace-period=0 --force >> "$OUT/fault.txt" 2>&1 || true
sleep 20
kubectl -n "$NAMESPACE" get pods -l app=vote | tee -a "$OUT/fault.txt"
printf 'health after pod kill: ' | tee -a "$OUT/fault.txt"
curl -sf "$VOTE_URL/health" | tee -a "$OUT/fault.txt"

echo "=== Rolling update to APP_VERSION=2.0.0 ===" | tee -a "$OUT/summary.txt"
kubectl -n "$NAMESPACE" set env deployment/vote APP_VERSION=2.0.0
kubectl -n "$NAMESPACE" set env deployment/result APP_VERSION=2.0.0
kubectl -n "$NAMESPACE" rollout status deployment/vote --timeout=180s | tee "$OUT/rolling-update.txt"
for i in $(seq 1 20); do
  printf 'check %s: ' "$i" >> "$OUT/rolling-update.txt"
  curl -sf "$VOTE_URL/health" >> "$OUT/rolling-update.txt" && echo " OK" >> "$OUT/rolling-update.txt"
  sleep 2
done
grep -o 'vote service v2.0.0' <(curl -sf "$VOTE_URL/") | tee -a "$OUT/rolling-update.txt"
