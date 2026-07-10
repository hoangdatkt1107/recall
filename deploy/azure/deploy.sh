#!/usr/bin/env bash
set -euo pipefail

GEMINI_API_KEY="${GEMINI_API_KEY:-}"
LOCATION="${LOCATION:-francecentral}"
STATE_FILE="$(dirname "$0")/.deploy-state.env"

# Persisted state: suffix + secrets survive across re-runs
if [[ -f "$STATE_FILE" ]]; then
  source "$STATE_FILE"
  echo "==> Resuming from saved state ($STATE_FILE)"
else
  SUFFIX="${SUFFIX:-$RANDOM}"
  PG_PASS="$(openssl rand -hex 16)"      
  JWT_SECRET="$(openssl rand -hex 32)"
  REFRESH_SECRET="$(openssl rand -hex 32)"
  ENC_KEY="$(openssl rand -hex 32)"
  cat > "$STATE_FILE" <<EOF
SUFFIX=$SUFFIX
PG_PASS=$PG_PASS
JWT_SECRET=$JWT_SECRET
REFRESH_SECRET=$REFRESH_SECRET
ENC_KEY=$ENC_KEY
EOF
  echo "==> New deploy; saved secrets to $STATE_FILE"
fi

# Names (derived from SUFFIX so they're stable across runs)
RG="${RG:-skw-rg}"
ENV_NAME="${ENV_NAME:-skw-env}"
ACR="skwacr${SUFFIX}"              
PG="skw-pg-${SUFFIX}"             
PG_DB="postgres"                  
PG_USER="skwadmin"
STORAGE="skwstore${SUFFIX}"        
BLOB_CONTAINER="uploads"
BACKEND_APP="skw-backend"
FRONTEND_APP="skw-frontend"

# Prereq checks
[[ -n "$GEMINI_API_KEY" ]] || { echo "ERROR: export GEMINI_API_KEY=... first." >&2; exit 1; }
docker info >/dev/null 2>&1 || { echo "ERROR: start Docker Desktop first (needed to build images)." >&2; exit 1; }
az account show >/dev/null 2>&1 || { echo "ERROR: run 'az login' first." >&2; exit 1; }

echo "==> RG=$RG LOCATION=$LOCATION SUFFIX=$SUFFIX  ACR=$ACR PG=$PG STORAGE=$STORAGE"
az extension add --name containerapp --upgrade -y >/dev/null
echo "==> Registering resource providers (fast if already done)..."
for ns in Microsoft.App Microsoft.OperationalInsights Microsoft.DBforPostgreSQL \
          Microsoft.Storage Microsoft.ContainerRegistry; do
  az provider register --namespace "$ns" --wait
done

echo "==> [1/8] Resource group"
az group show -n "$RG" -o none 2>/dev/null || az group create -n "$RG" -l "$LOCATION" -o none

echo "==> [2/8] Postgres Flexible (B1ms) + pgvector"
if az postgres flexible-server show -g "$RG" -n "$PG" -o none 2>/dev/null; then
  echo "    reusing existing server $PG"
else
  az postgres flexible-server create \
    --resource-group "$RG" --name "$PG" --location "$LOCATION" \
    --tier Burstable --sku-name Standard_B1ms --storage-size 32 --version 16 \
    --admin-user "$PG_USER" --admin-password "$PG_PASS" \
    --public-access 0.0.0.0 --yes -o none
fi
az postgres flexible-server parameter set \
  --resource-group "$RG" --server-name "$PG" --name azure.extensions --value vector -o none
PG_HOST="${PG}.postgres.database.azure.com"
DATABASE_URL="postgresql+asyncpg://${PG_USER}:${PG_PASS}@${PG_HOST}:5432/${PG_DB}?ssl=require"

echo "==> [3/8] Storage account + blob container"
az storage account show -n "$STORAGE" -g "$RG" -o none 2>/dev/null || \
  az storage account create -n "$STORAGE" -g "$RG" -l "$LOCATION" \
    --sku Standard_LRS --allow-blob-public-access false -o none
BLOB_CONN="$(az storage account show-connection-string -n "$STORAGE" -g "$RG" -o tsv)"
az storage container create --name "$BLOB_CONTAINER" --connection-string "$BLOB_CONN" -o none

echo "==> [4/8] Container registry + build images LOCALLY (Docker) and push"
az acr show -n "$ACR" -g "$RG" -o none 2>/dev/null || \
  az acr create -n "$ACR" -g "$RG" --sku Basic --admin-enabled true -o none
az acr login -n "$ACR"
echo "    building backend (linux/amd64 - slow on Apple Silicon, be patient)..."
docker build --platform linux/amd64 -t "${ACR}.azurecr.io/backend:v1" ./backend
docker push "${ACR}.azurecr.io/backend:v1"
ACR_USER="$(az acr credential show -n "$ACR" --query username -o tsv)"
ACR_PASS="$(az acr credential show -n "$ACR" --query 'passwords[0].value' -o tsv)"

echo "==> [5/8] Container Apps environment"
az containerapp env show -n "$ENV_NAME" -g "$RG" -o none 2>/dev/null || \
  az containerapp env create -n "$ENV_NAME" -g "$RG" -l "$LOCATION" -o none

echo "==> [6/8] Backend app"
if az containerapp show -n "$BACKEND_APP" -g "$RG" -o none 2>/dev/null; then
  az containerapp update -n "$BACKEND_APP" -g "$RG" --image "${ACR}.azurecr.io/backend:v1" -o none
else
  az containerapp create -n "$BACKEND_APP" -g "$RG" --environment "$ENV_NAME" \
    --image "${ACR}.azurecr.io/backend:v1" \
    --registry-server "${ACR}.azurecr.io" --registry-username "$ACR_USER" --registry-password "$ACR_PASS" \
    --target-port 8000 --ingress external --min-replicas 0 --max-replicas 1 \
    --cpu 0.5 --memory 1.0Gi \
    --secrets "db-url=$DATABASE_URL" "gemini-key=$GEMINI_API_KEY" "blob-conn=$BLOB_CONN" \
              "jwt=$JWT_SECRET" "refresh=$REFRESH_SECRET" "enc=$ENC_KEY" \
    --env-vars \
      "DATABASE_URL=secretref:db-url" \
      "GEMINI_API_KEY=secretref:gemini-key" \
      "AZURE_BLOB_CONNECTION_STRING=secretref:blob-conn" \
      "JWT_SECRET=secretref:jwt" "REFRESH_SECRET=secretref:refresh" "SECRETS_ENC_KEY=secretref:enc" \
      "STORAGE_BACKEND=azure_blob" "AZURE_BLOB_CONTAINER=${BLOB_CONTAINER}" \
      "LLM_PROVIDER=gemini" "EMBEDDING_PROVIDER=gemini" "RERANK_ENABLED=false" \
      "CORS_ORIGINS=https://placeholder" -o none
fi
BACKEND_FQDN="$(az containerapp show -n "$BACKEND_APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"
echo "    backend: https://${BACKEND_FQDN}"

echo "==> [7/8] Frontend app (backend URL baked in at build time)"
echo "    building frontend (linux/amd64 - slow, be patient)..."
docker build --platform linux/amd64 \
  --build-arg "NEXT_PUBLIC_API_URL=https://${BACKEND_FQDN}" \
  -t "${ACR}.azurecr.io/frontend:v1" ./frontend
docker push "${ACR}.azurecr.io/frontend:v1"
if az containerapp show -n "$FRONTEND_APP" -g "$RG" -o none 2>/dev/null; then
  az containerapp update -n "$FRONTEND_APP" -g "$RG" --image "${ACR}.azurecr.io/frontend:v1" -o none
else
  az containerapp create -n "$FRONTEND_APP" -g "$RG" --environment "$ENV_NAME" \
    --image "${ACR}.azurecr.io/frontend:v1" \
    --registry-server "${ACR}.azurecr.io" --registry-username "$ACR_USER" --registry-password "$ACR_PASS" \
    --target-port 3000 --ingress external --min-replicas 0 --max-replicas 1 \
    --cpu 0.25 --memory 0.5Gi -o none
fi
FRONTEND_FQDN="$(az containerapp show -n "$FRONTEND_APP" -g "$RG" --query properties.configuration.ingress.fqdn -o tsv)"

echo "==> [8/8] Point backend CORS at the frontend"
az containerapp update -n "$BACKEND_APP" -g "$RG" \
  --set-env-vars "CORS_ORIGINS=https://${FRONTEND_FQDN}" -o none

cat <<EOF

------------------------------------------------------------
   Deployed.
   App:      https://${FRONTEND_FQDN}
   API:      https://${BACKEND_FQDN}
   Postgres: ${PG_HOST}  (user ${PG_USER})
   Storage:  ${STORAGE} / container ${BLOB_CONTAINER}

Secrets are saved in ${STATE_FILE} (PG_PASS=${PG_PASS}).
First open of the app may take ~15-20s (scale-from-zero cold start).
------------------------------------------------------------
EOF
