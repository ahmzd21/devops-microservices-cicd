pipeline {
    agent any

    parameters {
        string(name: 'IMAGE_TAG', defaultValue: '', description: 'Docker image tag (defaults to Jenkins BUILD_NUMBER)')
        string(name: 'CLEANUP_DELAY_MINUTES', defaultValue: '30', description: 'Delay before automatic cleanup (minutes)')
        booleanParam(name: 'SKIP_CLEANUP', defaultValue: false, description: 'Skip automatic cleanup for manual experiments')
    }

    environment {
        DOCKERHUB_CRED = 'dockerhub-ahmzd21'
        IMAGE_TAG = "${params.IMAGE_TAG ?: env.BUILD_NUMBER}"
        APP_VERSION = "${env.IMAGE_TAG}"
        APP_URL = 'http://127.0.0.1:30080'
        RESULT_URL = 'http://127.0.0.1:30081'
        SELENIUM_URL = 'http://127.0.0.1:4444/wd/hub'
    }

    stages {
        stage('1. Code Fetch') {
            steps {
                echo "Repository      : ${env.GIT_URL}"
                echo "Current Branch  : ${env.GIT_BRANCH}"
                echo "Commit          : ${env.GIT_COMMIT}"
                checkout scm
                sh '''
                    echo "Checkout status : SUCCESS"
                    git rev-parse --abbrev-ref HEAD
                    git log -1 --oneline
                    git status --short
                '''
            }
        }

        stage('2. Code Build (Docker Agent)') {
            steps {
                sh '''
                    set -e
                    for svc in vote worker result; do
                        echo "=== Resolving dependencies for $svc ==="
                        docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
                            -e PYTHONDONTWRITEBYTECODE=1 \
                            -v "$WORKSPACE:/ws" -w "/ws/$svc" \
                            python:3.12-slim \
                            sh -c "pip install --no-cache-dir --target /tmp/deps -r requirements.txt && PYTHONPATH=/tmp/deps python -m compileall -q ."
                    done
                '''
            }
        }

        stage('3. Unit Testing') {
            steps {
                sh '''
                    set -e
                    mkdir -p reports/unit
                    for svc in vote worker result; do
                        echo "=== pytest: $svc ==="
                        docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
                            -e PYTHONDONTWRITEBYTECODE=1 \
                            -v "$WORKSPACE:/ws" -w "/ws/$svc" \
                            python:3.12-slim \
                            sh -c "pip install --no-cache-dir --target /tmp/deps -r requirements.txt && PYTHONPATH=/tmp/deps python -m pytest tests -q -p no:cacheprovider --junitxml=/ws/reports/unit/${svc}.xml"
                    done
                '''
            }
            post {
                always {
                    junit 'reports/unit/*.xml'
                }
            }
        }

        stage('4. Docker Image Creation & DockerHub Push') {
            steps {
                withCredentials([usernamePassword(credentialsId: env.DOCKERHUB_CRED,
                        usernameVariable: 'DOCKER_USER', passwordVariable: 'DOCKER_PASS')]) {
                    sh '''
                        set -e
                        echo "$DOCKER_PASS" | docker login -u "$DOCKER_USER" --password-stdin
                        for svc in vote worker result; do
                            echo "=== Building $DOCKER_USER/$svc:$IMAGE_TAG ==="
                            docker build -t "${DOCKER_USER}/${svc}:${IMAGE_TAG}" "${WORKSPACE}/${svc}"
                            docker tag "${DOCKER_USER}/${svc}:${IMAGE_TAG}" "${DOCKER_USER}/${svc}:latest"
                            docker push "${DOCKER_USER}/${svc}:${IMAGE_TAG}"
                            docker push "${DOCKER_USER}/${svc}:latest"
                        done
                        docker logout
                    '''
                }
            }
        }

        stage('5. Functional Testing (Selenium)') {
            steps {
                sh '''
                    set -e
                    docker compose -p lab-functional up -d redis postgres vote worker result selenium
                    for i in $(seq 1 60); do
                        if curl -sf http://127.0.0.1:30080/health >/dev/null && \
                           curl -sf http://127.0.0.1:30081/health >/dev/null; then
                            break
                        fi
                        sleep 2
                    done
                    curl -sf http://127.0.0.1:30080/health
                    curl -sf http://127.0.0.1:30081/health
                '''
                sh '''
                    set -e
                    mkdir -p reports/functional tests/screenshots
                    docker run --rm --user "$(id -u):$(id -g)" -e HOME=/tmp \
                        --network lab-functional_default \
                        -e APP_URL=http://vote:80 \
                        -e RESULT_URL=http://result:80 \
                        -e SELENIUM_URL=http://selenium:4444/wd/hub \
                        -e SCREENSHOT_DIR=/ws/tests/screenshots \
                        -v "$WORKSPACE:/ws" -w /ws/tests/functional \
                        python:3.12-slim \
                        sh -c "pip install --no-cache-dir --target /tmp/deps -r requirements.txt && PYTHONPATH=/tmp/deps python -m pytest -q -p no:cacheprovider --junitxml=/ws/reports/functional/results.xml --html=/ws/reports/functional/report.html --self-contained-html"
                '''
            }
            post {
                always {
                    sh 'docker compose -p lab-functional down -v --remove-orphans || true'
                    junit 'reports/functional/*.xml'
                    publishHTML(target: [
                        allowMissing: true, alwaysLinkToLastBuild: true, keepAll: true,
                        reportDir: 'reports/functional', reportFiles: 'report.html',
                        reportName: 'Selenium Functional Test Report'
                    ])
                    archiveArtifacts allowEmptyArchive: true, artifacts: 'tests/screenshots/*.png', onlyIfSuccessful: false
                }
            }
        }

        stage('6. Kubernetes Deployment (Minikube)') {
            steps {
                sh '''
                    set -e
                    kubectl config use-context minikube
                    minikube addons enable metrics-server || true
                    kubectl apply -f k8s/namespace.yaml
                    kubectl apply -f k8s/pv-pvc.yaml
                    kubectl apply -f k8s/redis.yaml
                    kubectl apply -f k8s/postgres.yaml
                    kubectl apply -f k8s/vote.yaml
                    kubectl apply -f k8s/worker.yaml
                    kubectl apply -f k8s/result.yaml
                    kubectl apply -f k8s/hpa.yaml
                    kubectl -n voting-app set image deployment/vote vote="ahmzd21/vote:${IMAGE_TAG}"
                    kubectl -n voting-app set image deployment/worker worker="ahmzd21/worker:${IMAGE_TAG}"
                    kubectl -n voting-app set image deployment/result result="ahmzd21/result:${IMAGE_TAG}"
                    kubectl -n voting-app set env deployment/vote APP_VERSION="${IMAGE_TAG}"
                    kubectl -n voting-app set env deployment/result APP_VERSION="${IMAGE_TAG}"
                    kubectl -n voting-app rollout status deployment/redis --timeout=180s
                    kubectl -n voting-app rollout status deployment/postgres --timeout=180s
                    kubectl -n voting-app rollout status deployment/vote --timeout=180s
                    kubectl -n voting-app rollout status deployment/worker --timeout=180s
                    kubectl -n voting-app rollout status deployment/result --timeout=180s
                    kubectl -n voting-app get pods,svc,hpa,pvc
                    curl -sf http://127.0.0.1:30080/health
                    curl -sf http://127.0.0.1:30081/health
                '''
            }
        }

        stage('7. Prometheus & Grafana Monitoring') {
            steps {
                sh '''
                    set -e
                    kubectl create namespace monitoring --dry-run=client -o yaml | kubectl apply -f -
                    helm repo add prometheus-community https://prometheus-community.github.io/helm-charts || true
                    helm repo update
                    helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
                        --namespace monitoring -f monitoring/values.yaml --wait --timeout 600s
                    kubectl apply -f monitoring/grafana-dashboard-configmap.yaml
                    kubectl -n monitoring rollout status deployment/kube-prometheus-stack-grafana --timeout=300s
                    kubectl -n monitoring get pods,svc
                '''
            }
        }

        stage('8. Workload Generation & Scaling Verification') {
            steps {
                sh '''
                    set -e
                    mkdir -p reports/load
                    echo "=== HPA before normal load ==="
                    kubectl -n voting-app get hpa vote-hpa
                    docker run --rm --network host --user "$(id -u):$(id -g)" -e HOME=/tmp \
                        -v "$WORKSPACE:/ws" -w /ws/tests \
                        python:3.12-slim \
                        sh -c "pip install --no-cache-dir --target /tmp/deps 'locust>=2.30,<3' && PYTHONPATH=/tmp/deps python -m locust -f locustfile.py --headless --host http://127.0.0.1:30080 --users 10 --spawn-rate 2 --run-time 30s --html /ws/reports/load/normal.html --csv /ws/reports/load/normal"
                    echo "=== HPA after normal load ==="
                    kubectl -n voting-app get hpa vote-hpa
                    docker run --rm --network host --user "$(id -u):$(id -g)" -e HOME=/tmp \
                        -v "$WORKSPACE:/ws" -w /ws/tests \
                        python:3.12-slim \
                        sh -c "pip install --no-cache-dir --target /tmp/deps 'locust>=2.30,<3' && PYTHONPATH=/tmp/deps python -m locust -f locustfile.py --headless --host http://127.0.0.1:30080 --users 80 --spawn-rate 10 --run-time 90s --html /ws/reports/load/increased.html --csv /ws/reports/load/increased"
                    echo "=== HPA after increased load ==="
                    kubectl -n voting-app get hpa vote-hpa
                    kubectl -n voting-app get pods -l app=vote
                    kubectl -n voting-app top pods || true
                    curl -sf http://127.0.0.1:30081/api/results
                '''
                archiveArtifacts allowEmptyArchive: true, artifacts: 'reports/load/*.html, reports/load/*.csv', onlyIfSuccessful: false
            }
        }

        stage('9. Cleanup') {
            when {
                expression { return !params.SKIP_CLEANUP }
            }
            steps {
                echo "Keeping application and monitoring available for ${params.CLEANUP_DELAY_MINUTES} minutes for verification..."
                sleep time: Integer.valueOf(params.CLEANUP_DELAY_MINUTES), unit: 'MINUTES'
                sh '''
                    set -e
                    kubectl delete -f k8s/ --ignore-not-found=true
                    kubectl -n voting-app delete pvc postgres-pvc --ignore-not-found=true
                    kubectl delete pv postgres-pv --ignore-not-found=true
                    helm uninstall kube-prometheus-stack -n monitoring || true
                    kubectl delete namespace monitoring --ignore-not-found=true --wait=false
                    kubectl delete namespace voting-app --ignore-not-found=true --wait=false
                    docker compose -p lab-functional down -v --remove-orphans || true
                    docker ps -a --format '{{.ID}} {{.Image}}' \
                        | awk '$2 ~ /(ahmzd21\\/|selenium\\/|redis:|postgres:)/ {print $1}' \
                        | xargs -r docker stop | xargs -r docker rm || true
                    for svc in vote worker result; do
                        docker images "ahmzd21/$svc" -q | xargs -r docker rmi -f || true
                    done
                    echo "Cleanup complete"
                '''
            }
        }
    }
}
