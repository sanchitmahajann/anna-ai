# Product Image Processor API

AI-powered image processing service that transforms product photos into professional e-commerce images. Built for Google Cloud Platform with Cloud Run deployment.

## Features

- **AI Image Transformation**: Converts product photos into marketable e-commerce images
- **Vendor-Agnostic Processing**: Abstraction layer supports multiple AI providers
- **Cloud-Native**: Built for GCP with Cloud Run, GCS, and Secret Manager
- **Production-Ready**: Structured logging, error handling, and health checks

## Architecture

```
Client → FastAPI (Cloud Run) → AI Processor (Replicate) → GCS → Signed URL
```

## Project Structure

```
app/
├── main.py                      # FastAPI entry point
├── config.py                    # Configuration management
├── api/
│   └── process_image.py         # /process-image endpoint
├── services/
│   ├── gcs_service.py           # Google Cloud Storage operations
│   ├── secret_manager.py        # Secret Manager access
│   └── image_processors/
│       ├── base.py              # Abstract processor interface
│       ├── factory.py           # Processor factory
│       └── replicate.py         # Replicate API implementation
└── utils/
    ├── file_validation.py       # Image validation
    └── logger.py                # Structured logging
```

## API Contract

### POST /process-image

Transform a product image into a professional e-commerce photo.

**Request:**
```
Content-Type: multipart/form-data
```

| Field  | Type   | Required | Description                    |
|--------|--------|----------|--------------------------------|
| image  | File   | Yes      | Product image (JPEG/PNG/WebP)  |
| prompt | String | No       | Custom transformation prompt   |

**Response (200 OK):**
```json
{
  "image_url": "https://storage.googleapis.com/..."
}
```

**Response (4xx/5xx Error):**
```json
{
  "error": "reason"
}
```

### Validation Rules

- **Allowed types**: `image/jpeg`, `image/png`, `image/webp`
- **Max file size**: 5 MB
- **Corrupt images**: Rejected with 400 error

## Local Development

### Prerequisites

- Python 3.12+
- GCP project with enabled APIs:
  - Cloud Storage
  - Secret Manager
- Service account key (for local development)

### Setup

1. **Clone and install dependencies:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   export GCP_PROJECT_ID=your-project-id
   export GCS_BUCKET_NAME=your-bucket-name
   export AI_API_SECRET_NAME=ai-api-key
   export IMAGE_PROCESSOR_PROVIDER=replicate
   export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
   ```

3. **Run locally:**
   ```bash
   python -m app.main
   ```

   Or with uvicorn directly:
   ```bash
   uvicorn app.main:app --reload --port 8080
   ```

4. **Access API docs:**
   Open http://localhost:8080/docs

## GCP Deployment

### 1. Create GCP Resources

```bash
# Set variables
PROJECT_ID=your-project-id
REGION=us-central1
BUCKET_NAME=your-bucket-name
SA_NAME=image-processor-sa

# Enable APIs
gcloud services enable \
  run.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com

# Create service account
gcloud iam service-accounts create $SA_NAME \
  --display-name="Image Processor Service Account"

# Grant permissions
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"

# Create GCS bucket with lifecycle rule
gsutil mb -l $REGION gs://$BUCKET_NAME

# Set lifecycle rule (auto-delete after 24 hours)
cat > /tmp/lifecycle.json << 'EOF'
{
  "lifecycle": {
    "rule": [
      {
        "action": {"type": "Delete"},
        "condition": {"age": 1}
      }
    ]
  }
}
EOF
gsutil lifecycle set /tmp/lifecycle.json gs://$BUCKET_NAME

# Create secret for AI API key
echo -n "your-replicate-api-key" | \
  gcloud secrets create ai-api-key --data-file=-
```

### 2. Build and Push Container

```bash
# Create Artifact Registry repository
gcloud artifacts repositories create image-processor \
  --repository-format=docker \
  --location=$REGION

# Configure Docker
gcloud auth configure-docker $REGION-docker.pkg.dev

# Build and push
docker build -t $REGION-docker.pkg.dev/$PROJECT_ID/image-processor/api:latest .
docker push $REGION-docker.pkg.dev/$PROJECT_ID/image-processor/api:latest
```

### 3. Deploy to Cloud Run

```bash
gcloud run deploy product-image-processor \
  --image=$REGION-docker.pkg.dev/$PROJECT_ID/image-processor/api:latest \
  --region=$REGION \
  --platform=managed \
  --allow-unauthenticated \
  --service-account=$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com \
  --set-env-vars="GCP_PROJECT_ID=$PROJECT_ID,GCS_BUCKET_NAME=$BUCKET_NAME,IMAGE_PROCESSOR_PROVIDER=replicate,AI_API_SECRET_NAME=ai-api-key" \
  --timeout=300 \
  --concurrency=1 \
  --cpu=2 \
  --memory=2Gi
```

### Alternative: Deploy with YAML

```bash
# Edit cloudrun.yaml with your values, then:
gcloud run services replace cloudrun.yaml --region=$REGION
```

## Example Usage

### cURL

```bash
# Basic usage
curl -X POST "https://your-service-url.run.app/process-image" \
  -F "image=@product.jpg" \
  -o response.json

# With custom prompt
curl -X POST "https://your-service-url.run.app/process-image" \
  -F "image=@product.jpg" \
  -F "prompt=Transform into a luxury product shot with dark background" \
  -o response.json
```

### Python

```python
import requests

url = "https://your-service-url.run.app/process-image"

with open("product.jpg", "rb") as f:
    response = requests.post(
        url,
        files={"image": ("product.jpg", f, "image/jpeg")},
        data={"prompt": "Professional e-commerce photo"}
    )

print(response.json())
# {"image_url": "https://storage.googleapis.com/..."}
```

## Swapping Image Processors

The service uses a vendor-agnostic abstraction layer. To add a new processor:

1. **Create implementation in `app/services/image_processors/`:**

   ```python
   from app.services.image_processors.base import ImageProcessor, ProcessingResult

   class MyProcessor(ImageProcessor):
       def process(self, input_image_path: str, prompt: str, output_path: str) -> ProcessingResult:
           # Your implementation
           pass
       
       def health_check(self) -> bool:
           return True
       
       @property
       def provider_name(self) -> str:
           return "myprovider"
   ```

2. **Register in factory (`app/services/image_processors/factory.py`):**

   ```python
   from app.services.image_processors.myprovider import MyProcessor

   class ImageProcessorFactory:
       PROCESSORS = {
           "replicate": ReplicateProcessor,
           "myprovider": MyProcessor,  # Add here
       }
   ```

3. **Set environment variable:**
   ```bash
   export IMAGE_PROCESSOR_PROVIDER=myprovider
   ```

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `GCP_PROJECT_ID` | GCP project ID | Required |
| `GCS_BUCKET_NAME` | Storage bucket name | Required |
| `AI_API_SECRET_NAME` | Secret Manager secret name | `ai-api-key` |
| `IMAGE_PROCESSOR_PROVIDER` | AI provider name | `replicate` |
| `PROCESSING_TIMEOUT_SECONDS` | AI processing timeout | `300` |
| `MAX_FILE_SIZE_BYTES` | Max upload size | `5242880` (5MB) |
| `DEFAULT_IMAGE_PROMPT` | Default transformation prompt | See config.py |
| `DEBUG` | Enable debug logging | `false` |
| `PORT` | Server port | `8080` |

## Known Limitations

1. **Synchronous Processing**: Requests block until AI processing completes (can take 30-120 seconds)
2. **No Authentication**: Service is publicly accessible (add Cloud IAM for production)
3. **Single Provider**: Only Replicate is implemented (add more as needed)
4. **No Retry Logic**: Failed AI requests are not automatically retried
5. **Image Size**: Large images may timeout; preprocessing not included
6. **Rate Limits**: Subject to Replicate API rate limits

## Monitoring

Logs are structured for Google Cloud Logging:

```json
{
  "severity": "INFO",
  "timestamp": "2024-01-15T10:30:00.000Z",
  "message": "Image processing completed",
  "request_id": "abc-123",
  "processing_time_ms": 45000,
  "input_size": 1234567
}
```

View logs in Cloud Console or via CLI:
```bash
gcloud logging read "resource.type=cloud_run_revision AND resource.labels.service_name=product-image-processor" --limit=50
```

## License

MIT

