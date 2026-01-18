# Anna AI - Product Image Processor

AI-powered image processing service that transforms product photos into professional e-commerce images. Uses **Gemini Vision** for intelligent context analysis and **NanoBanana** for image generation.

## Features

- **Smart Analysis**: Gemini Vision analyzes products to understand context (modern vs traditional, appropriate backdrop, lighting)
- **AI Image Generation**: NanoBanana transforms images based on Gemini's analysis
- **Web Interface**: Beautiful drag-and-drop UI for image upload and download
- **API Access**: REST API for integration with other services
- **Cloud-Native**: Built for GCP with Cloud Run, GCS, and Secret Manager

## Architecture

```
                    ┌─────────────────┐
                    │   Web UI / API  │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │  Upload Image   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │ Gemini Vision   │
                    │ - Analyze image │
                    │ - Detect subject│
                    │ - Choose style  │
                    │ - Generate prompt│
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │   NanoBanana    │
                    │ - img2img gen   │
                    │ - Apply style   │
                    └────────┬────────┘
                             │
                    ┌────────▼────────┐
                    │  Return Result  │
                    └─────────────────┘
```

## Project Structure

```
app/
├── main.py                      # FastAPI entry point
├── config.py                    # Configuration management
├── static/                      # Web interface
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── api/
│   └── process_image.py         # /process-image endpoint
├── services/
│   ├── gcs_service.py           # Google Cloud Storage
│   ├── secret_manager.py        # Secret Manager access
│   ├── gemini_analyzer.py       # Gemini Vision analysis
│   └── image_processors/
│       ├── base.py              # Abstract processor interface
│       ├── factory.py           # Processor factory
│       └── nanobanana.py        # NanoBanana implementation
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

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| image | File | Yes | Product image (JPEG/PNG/WebP, max 5MB) |
| include_analysis | Boolean | No | Include Gemini analysis in response |

**Response (200 OK):**
```json
{
  "image_url": "https://storage.googleapis.com/...",
  "analysis": {
    "subject": "red leather handbag",
    "category": "fashion",
    "style": "luxury minimalist",
    "backdrop": "gradient gray",
    "lighting": "soft studio lighting",
    "prompt_used": "Professional e-commerce..."
  }
}
```

## Web Interface

Access the web UI at the root URL (`/`):

- Drag and drop or click to upload images
- See AI analysis results
- Download processed images
- Works on desktop and mobile

## Local Development

### Prerequisites

- Python 3.12+
- GCP project with enabled APIs
- Gemini API key (used for both analysis and image generation)

> **Note**: NanoBanana is Google's internal name for Gemini image generation. Only one Gemini API key is needed.

### Setup

1. **Clone and install dependencies:**
   ```bash
   git clone https://github.com/sanchitmahajann/anna-ai.git
   cd anna-ai
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Set environment variables:**
   ```bash
   export GCP_PROJECT_ID="anna-ai-a3ddd"
   export GCS_BUCKET_NAME="anna-ai-images"
   export GEMINI_API_SECRET_NAME="gemini-api-key"
   export GOOGLE_APPLICATION_CREDENTIALS="./service-account.json"
   ```

3. **Run locally:**
   ```bash
   python -m app.main
   ```

4. **Access:**
   - Web UI: http://localhost:8080
   - API Docs: http://localhost:8080/docs

## GCP Setup (Web Console)

### 1. Enable APIs
Go to [APIs & Services](https://console.cloud.google.com/apis/library):
- Cloud Run API
- Cloud Storage API
- Secret Manager API
- Artifact Registry API
- Cloud Build API

### 2. Create GCS Bucket
Go to [Cloud Storage](https://console.cloud.google.com/storage):
1. Click **Create**
2. Name: `anna-ai-images`
3. Region: `asia-south1 (Mumbai)`
4. Add lifecycle rule: Delete after 1 day

### 3. Create Secrets
Go to [Secret Manager](https://console.cloud.google.com/security/secret-manager):

**Gemini API Key:**
1. Click **Create Secret**
2. Name: `gemini-api-key`
3. Value: Your Gemini API key from [Google AI Studio](https://makersuite.google.com/app/apikey)

### 4. Create Service Account
Go to [IAM & Admin > Service Accounts](https://console.cloud.google.com/iam-admin/serviceaccounts):
1. Click **Create Service Account**
2. Name: `image-processor-sa`
3. Add roles:
   - Storage Object Admin
   - Secret Manager Secret Accessor
4. Create and download JSON key

### 5. Deploy to Cloud Run

**Option A: Quick Deploy (Recommended)**
```bash
./deploy.sh anna-ai-a3ddd asia-south1
```

**Option B: Manual Deploy via Console**
Go to [Cloud Run](https://console.cloud.google.com/run):
1. Click **Create Service**
2. Select **Continuously deploy from a repository**
3. Connect GitHub → Select `sanchitmahajann/anna-ai`
4. Configure:
   - Region: `asia-south1`
   - Memory: 2 GiB
   - CPU: 2
   - Timeout: 300s
   - Concurrency: 1
5. Add environment variables:
   - `GCP_PROJECT_ID`: anna-ai-a3ddd
   - `GCS_BUCKET_NAME`: anna-ai-images
   - `GEMINI_API_SECRET_NAME`: gemini-api-key
6. Select service account: `image-processor-sa`
7. Click **Create**

## Configuration

| Variable | Description | Default |
|----------|-------------|---------|
| `GCP_PROJECT_ID` | GCP project ID | Required |
| `GCS_BUCKET_NAME` | Storage bucket name | Required |
| `GEMINI_API_SECRET_NAME` | Gemini API key secret name | `gemini-api-key` |
| `GEMINI_ANALYSIS_MODEL` | Model for image analysis | `gemini-1.5-flash` |
| `GEMINI_IMAGE_MODEL` | Model for image generation | `gemini-2.0-flash-exp` |
| `PROCESSING_TIMEOUT_SECONDS` | AI processing timeout | `300` |
| `MAX_FILE_SIZE_BYTES` | Max upload size | `5242880` (5MB) |
| `REQUIRE_AUTH` | Require API key authentication | `false` |
| `ALLOWED_ORIGINS` | CORS allowed origins | `*` |
| `DEBUG` | Enable debug logging | `false` |
| `PORT` | Server port | `8080` |

## Example Usage

### cURL

```bash
# Basic usage
curl -X POST "https://your-service.run.app/process-image" \
  -F "image=@product.jpg"

# With analysis
curl -X POST "https://your-service.run.app/process-image" \
  -F "image=@product.jpg" \
  -F "include_analysis=true"
```

### Python

```python
import requests

url = "https://your-service.run.app/process-image"

with open("product.jpg", "rb") as f:
    response = requests.post(
        url,
        files={"image": ("product.jpg", f, "image/jpeg")},
        data={"include_analysis": "true"}
    )

result = response.json()
print(f"Image URL: {result['image_url']}")
print(f"Analysis: {result['analysis']}")
```

## Pipeline Details

### Gemini Analysis

Gemini Vision analyzes the input image and determines:
- **Subject**: What the product is
- **Category**: Product category (fashion, electronics, etc.)
- **Style**: Modern, traditional, luxury, rustic, etc.
- **Backdrop**: White, gradient, lifestyle, traditional fabric, etc.
- **Lighting**: Studio, natural, dramatic, warm ambient
- **Color Palette**: Complementary colors for the scene

### Generated Prompt Example

For a traditional Indian brass lamp, Gemini might generate:

```
Professional e-commerce product photograph of ornate brass diya lamp.
Traditional Indian aesthetic with warm fabric backdrop.
Warm ambient lighting, rich gold and burgundy color scheme.
Sharp focus on the product, realistic soft shadow beneath.
High-quality commercial photography, no text, no watermark.
```

## Known Limitations

1. **Processing Time**: Expect 30-120 seconds for AI processing
2. **No Authentication**: Add Cloud IAM for production
3. **Rate Limits**: Subject to Gemini and NanoBanana API limits
4. **Image Size**: Large images may timeout

## License

MIT
