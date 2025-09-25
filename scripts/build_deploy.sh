#!/usr/bin/env bash
set -euo pipefail

# Build, push, and deploy the General Agent app to Kubernetes using Helm.
# - Builds a linux/amd64 image from Mac ARM via docker buildx
# - Pushes to Azure Container Registry: tradingaz.azurecr.io
# - Splits .env into ConfigMap (non-secrets) and Secret (keys/tokens/passwords)
# - Applies ConfigMap/Secret and performs helm upgrade/install
#
# Requirements:
# - Docker Desktop with buildx
# - kubectl + access to the target cluster
# - helm
# - Azure CLI (optional) for 'az acr login' if you don't have docker login creds
#
# Usage:
#   scripts/build_deploy.sh [IMAGE_TAG] [NAMESPACE]
#     IMAGE_TAG  - default: latest
#     NAMESPACE  - default: general-agent
#
# Optional environment variables:
#   ACR_USERNAME / ACR_PASSWORD  - if provided, will create a Kubernetes imagePullSecret and configure Helm to use it.
#
# Notes:
# - This script assumes your helm chart is at helm/general-agent
# - The Deployment expects:
#     - ConfigMap named 'general-agent-config'
#     - Secret named 'general-agent-secret'
# - Service is LoadBalancer; access / and /docs on the external IP after deployment.

IMAGE_TAG="${1:-latest}"
NAMESPACE="${2:-general-agent}"

ACR_HOST="tradingaz.azurecr.io"
ACR_NAME="tradingaz" # for az acr login
IMAGE_NAME="general-agent"
FULL_IMAGE="${ACR_HOST}/${IMAGE_NAME}:${IMAGE_TAG}"

RELEASE="general-agent"
CHART_DIR="helm/general-agent"

CONFIGMAP_NAME="general-agent-config"
SECRET_NAME="general-agent-secret"

# Helper functions
info()  { echo "[INFO] $*"; }
warn()  { echo "[WARN] $*" >&2; }
error() { echo "[ERROR] $*" >&2; exit 1; }

# Pre-flight checks
command -v docker >/dev/null 2>&1 || error "docker not found"
command -v kubectl >/dev/null 2>&1 || error "kubectl not found"
command -v helm >/dev/null 2>&1 || error "helm not found"

if [[ ! -f ".env" ]]; then
  error ".env file not found in repository root"
fi

# Docker login to ACR
if command -v az >/dev/null 2>&1; then
  info "Attempting 'az acr login --name ${ACR_NAME}' (ignore if you use docker login)..."
  if ! az acr login --name "${ACR_NAME}" >/dev/null 2>&1; then
    warn "az acr login failed or not authorized. Ensure you are docker-logged-in to ${ACR_HOST}."
  else
    info "az acr login successful."
  fi
else
  warn "Azure CLI not found. Ensure you are docker-logged-in to ${ACR_HOST}."
fi

# Ensure docker buildx builder exists/selected
if ! docker buildx inspect clinebuilder >/dev/null 2>&1; then
  info "Creating buildx builder 'clinebuilder'..."
  docker buildx create --name clinebuilder --use
else
  info "Using existing buildx builder 'clinebuilder'"
  docker buildx use clinebuilder
fi

# Build and push (cross-compile to linux/amd64 from Mac ARM)
info "Building and pushing image: ${FULL_IMAGE} (platform linux/amd64)..."
docker buildx build \
  --platform linux/amd64 \
  -t "${FULL_IMAGE}" \
  --push \
  .

# Prepare namespace
if ! kubectl get ns "${NAMESPACE}" >/dev/null 2>&1; then
  info "Creating namespace: ${NAMESPACE}"
  kubectl create namespace "${NAMESPACE}"
else
  info "Namespace ${NAMESPACE} already exists"
fi

# Split .env into ConfigMap vs Secret
TMP_CONFIG="$(mktemp)"
TMP_SECRET="$(mktemp)"
cleanup() { rm -f "${TMP_CONFIG}" "${TMP_SECRET}" || true; }
trap cleanup EXIT

info "Splitting .env into ConfigMap (non-secret) and Secret (keys)..."
# Keys containing these tokens are treated as secrets (case-insensitive)
# Adjust the pattern as necessary for your environment variables.
shopt -s nocasematch
while IFS= read -r line || [[ -n "${line}" ]]; do
  # Skip comments and blank lines
  [[ "${line}" =~ ^[[:space:]]*$ ]] && continue
  [[ "${line}" =~ ^[[:space:]]*# ]] && continue

  # Extract key and value (first '=' splits)
  key="${line%%=*}"
  val="${line#*=}"
  key="$(echo "${key}" | xargs)" # trim whitespace

  # Classify
  if [[ "${key}" =~ (KEY|SECRET|PASSWORD|TOKEN|API_KEY|ACCESS_KEY|CONNECTION_STRING) ]]; then
    echo "${key}=${val}" >> "${TMP_SECRET}"
  else
    echo "${key}=${val}" >> "${TMP_CONFIG}"
  fi
done < .env
shopt -u nocasematch

# Create/Apply ConfigMap and Secret (allow empty by creating bare resources if needed)
if [[ -s "${TMP_CONFIG}" ]]; then
  info "Applying ConfigMap ${CONFIGMAP_NAME} from filtered .env..."
  kubectl create configmap "${CONFIGMAP_NAME}" \
    --from-env-file="${TMP_CONFIG}" \
    -n "${NAMESPACE}" \
    --dry-run=client -o yaml | kubectl apply -f -
else
  info "Creating empty ConfigMap ${CONFIGMAP_NAME} (no non-secret keys)..."
  kubectl create configmap "${CONFIGMAP_NAME}" \
    -n "${NAMESPACE}" \
    --dry-run=client -o yaml | kubectl apply -f -
fi

if [[ -s "${TMP_SECRET}" ]]; then
  info "Applying Secret ${SECRET_NAME} from filtered .env..."
  kubectl create secret generic "${SECRET_NAME}" \
    --from-env-file="${TMP_SECRET}" \
    -n "${NAMESPACE}" \
    --dry-run=client -o yaml | kubectl apply -f -
else
  info "Creating empty Secret ${SECRET_NAME} (no secret keys)..."
  kubectl create secret generic "${SECRET_NAME}" \
    -n "${NAMESPACE}" \
    --dry-run=client -o yaml | kubectl apply -f -
fi

# Optionally create imagePullSecret if registry credentials are provided
declare -a HELM_PULL_SECRET_FLAG=()
if [[ -n "${ACR_USERNAME:-}" && -n "${ACR_PASSWORD:-}" ]]; then
  info "Creating/Updating imagePullSecret 'acr-pull-secret' in ${NAMESPACE}..."
  kubectl create secret docker-registry acr-pull-secret \
    --docker-server="${ACR_HOST}" \
    --docker-username="${ACR_USERNAME}" \
    --docker-password="${ACR_PASSWORD}" \
    -n "${NAMESPACE}" \
    --dry-run=client -o yaml | kubectl apply -f -
  HELM_PULL_SECRET_FLAG=(--set imagePullSecrets[0].name=acr-pull-secret)
else
  info "No ACR_USERNAME/ACR_PASSWORD provided; assuming cluster has pull access to ${ACR_HOST}"
fi

# Helm upgrade/install
info "Deploying with Helm (release: ${RELEASE}, namespace: ${NAMESPACE})..."
if [[ ${#HELM_PULL_SECRET_FLAG[@]} -gt 0 ]]; then
  helm upgrade --install "${RELEASE}" "${CHART_DIR}" \
    -n "${NAMESPACE}" \
    --set image.repository="${ACR_HOST}/${IMAGE_NAME}" \
    --set image.tag="${IMAGE_TAG}" \
    --set configMapName="${CONFIGMAP_NAME}" \
    --set secretName="${SECRET_NAME}" \
    "${HELM_PULL_SECRET_FLAG[@]}"
else
  helm upgrade --install "${RELEASE}" "${CHART_DIR}" \
    -n "${NAMESPACE}" \
    --set image.repository="${ACR_HOST}/${IMAGE_NAME}" \
    --set image.tag="${IMAGE_TAG}" \
    --set configMapName="${CONFIGMAP_NAME}" \
    --set secretName="${SECRET_NAME}"
fi

# Wait for rollout
info "Waiting for rollout to complete..."
kubectl rollout status deploy/"${RELEASE}" -n "${NAMESPACE}"

# Show service details
info "Service details:"
kubectl get svc "${RELEASE}" -n "${NAMESPACE}"

echo
info "If your cluster provides an external IP:"
echo "  EXTERNAL_IP=\$(kubectl get svc ${RELEASE} -n ${NAMESPACE} -o jsonpath='{.status.loadBalancer.ingress[0].ip}')"
echo "  echo http://\${EXTERNAL_IP}:80/"
echo "  echo http://\${EXTERNAL_IP}:80/docs"
echo
info "If your cluster provides an external hostname:"
echo "  HOSTNAME=\$(kubectl get svc ${RELEASE} -n ${NAMESPACE} -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')"
echo "  echo http://\${HOSTNAME}:80/"
echo "  echo http://\${HOSTNAME}:80/docs"
