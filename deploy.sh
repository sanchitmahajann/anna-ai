#!/bin/bash
# Anna AI - Cloud Run Deployment Script
# 
# Usage: ./deploy.sh [PROJECT_ID] [REGION]
#
# Prerequisites:
# 1. gcloud CLI installed and authenticated
# 2. Docker installed (for local builds)
# 3. Required APIs enabled (Cloud Run, Artifact Registry, Secret Manager)

set -e

# Configuration
PROJECT_ID="${1:-anna-ai-a3ddd}"
REGION="${2:-asia-south1}"
SERVICE_NAME="anna-ai"
IMAGE_NAME="anna-ai"
REPO_NAME="anna-ai-repo"
BUCKET_NAME="anna-ai-images"
SA_NAME="image-processor-sa"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}   Anna AI - Cloud Run Deployment${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo "Project: $PROJECT_ID"
echo "Region: $REGION"
echo "Service: $SERVICE_NAME"
echo ""

# Set project
echo -e "${YELLOW}Setting GCP project...${NC}"
gcloud config set project "$PROJECT_ID"

# Ensure Artifact Registry repository exists
echo -e "${YELLOW}Ensuring Artifact Registry repository exists...${NC}"
gcloud artifacts repositories describe "$REPO_NAME" \
    --project "$PROJECT_ID" \
    --location="$REGION" 2>/dev/null || \
gcloud artifacts repositories create "$REPO_NAME" \
    --project "$PROJECT_ID" \
    --repository-format=docker \
    --location="$REGION" \
    --description="Anna AI Docker images"

# Build and push image
IMAGE_URL="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}/${IMAGE_NAME}:latest"

echo -e "${YELLOW}Building and pushing Docker image...${NC}"
echo "Image: $IMAGE_URL"

gcloud builds submit \
    --project "$PROJECT_ID" \
    --tag "$IMAGE_URL" \
    --timeout=20m \
    .

# Get service account email
SA_EMAIL="${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com"

echo -e "${YELLOW}Deploying to Cloud Run...${NC}"

# Deploy to Cloud Run
gcloud run deploy "$SERVICE_NAME" \
    --project "$PROJECT_ID" \
    --image "$IMAGE_URL" \
    --region "$REGION" \
    --platform managed \
    --service-account "$SA_EMAIL" \
    --memory 2Gi \
    --cpu 2 \
    --timeout 300 \
    --concurrency 1 \
    --max-instances 10 \
    --min-instances 0 \
    --set-env-vars "GCP_PROJECT_ID=$PROJECT_ID" \
    --set-env-vars "GCS_BUCKET_NAME=$BUCKET_NAME" \
    --set-env-vars "GEMINI_API_SECRET_NAME=gemini-api-key" \
    --set-env-vars "PROCESSING_TIMEOUT_SECONDS=300" \
    --set-env-vars "REQUIRE_AUTH=false" \
    --set-env-vars "ALLOWED_ORIGINS=*" \
    --allow-unauthenticated

# Get service URL
SERVICE_URL=$(gcloud run services describe "$SERVICE_NAME" \
    --region "$REGION" \
    --format "value(status.url)")

echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}   Deployment Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "Service URL: ${GREEN}$SERVICE_URL${NC}"
echo ""
echo "Test the deployment:"
echo "  curl $SERVICE_URL/health"
echo ""
echo "Access the web UI:"
echo "  open $SERVICE_URL"
echo ""
