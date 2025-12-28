"""
Replicate API implementation of ImageProcessor.

Uses Replicate's hosted AI models for image transformation.
"""

import base64
import time
import httpx
from pathlib import Path
from typing import Optional

from app.services.image_processors.base import ImageProcessor, ProcessingResult
from app.services.secret_manager import SecretManagerService
from app.utils import get_logger
from app.config import get_config

logger = get_logger(__name__)


class ReplicateProcessor(ImageProcessor):
    """
    Image processor using Replicate API.
    
    Supports various img2img models hosted on Replicate.
    """
    
    # Default model for image transformation
    DEFAULT_MODEL = "stability-ai/sdxl:39ed52f2a78e934b3ba6e2a89f5b1c712de7dfea535525255b1aa35c5565e08b"
    
    REPLICATE_API_URL = "https://api.replicate.com/v1/predictions"
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        model_version: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        """
        Initialize Replicate processor.
        
        Args:
            api_key: Replicate API key. If None, loads from Secret Manager.
            model_version: Override default model version.
            timeout_seconds: API timeout in seconds.
        """
        config = get_config()
        
        self._api_key = api_key
        self._model_version = model_version or self.DEFAULT_MODEL
        self._timeout = timeout_seconds or config.image_processing.processing_timeout_seconds
        
        # Lazy load API key from Secret Manager if not provided
        self._secret_service: Optional[SecretManagerService] = None
    
    def _get_api_key(self) -> str:
        """Get API key, loading from Secret Manager if needed."""
        if self._api_key:
            return self._api_key
        
        if self._secret_service is None:
            self._secret_service = SecretManagerService()
        
        config = get_config()
        self._api_key = self._secret_service.get_secret(config.gcp.secret_name)
        return self._api_key
    
    def _encode_image_base64(self, image_path: str) -> str:
        """Encode image file to base64 data URI."""
        path = Path(image_path)
        suffix = path.suffix.lower()
        
        mime_types = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }
        
        mime_type = mime_types.get(suffix, "image/png")
        
        with open(image_path, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        
        return f"data:{mime_type};base64,{encoded}"
    
    def process(
        self,
        input_image_path: str,
        prompt: str,
        output_path: str,
    ) -> ProcessingResult:
        """
        Process image using Replicate API.
        
        Args:
            input_image_path: Path to input image.
            prompt: Transformation prompt.
            output_path: Path for output image.
        
        Returns:
            ProcessingResult with status and output path.
        """
        start_time = time.time()
        
        try:
            api_key = self._get_api_key()
            
            # Encode image for API
            image_data = self._encode_image_base64(input_image_path)
            
            # Create prediction
            prediction_id = self._create_prediction(api_key, image_data, prompt)
            
            if not prediction_id:
                return ProcessingResult(
                    success=False,
                    error_message="Failed to create prediction",
                    processing_time_ms=self._elapsed_ms(start_time),
                )
            
            # Poll for result
            output_url = self._wait_for_prediction(api_key, prediction_id)
            
            if not output_url:
                return ProcessingResult(
                    success=False,
                    error_message="Prediction failed or timed out",
                    processing_time_ms=self._elapsed_ms(start_time),
                )
            
            # Download result
            self._download_result(output_url, output_path)
            
            elapsed_ms = self._elapsed_ms(start_time)
            logger.info(
                "Image processed successfully",
                processing_time_ms=elapsed_ms,
                model=self._model_version,
            )
            
            return ProcessingResult(
                success=True,
                output_path=output_path,
                processing_time_ms=elapsed_ms,
            )
            
        except Exception as e:
            logger.error("Image processing failed", error=str(e))
            return ProcessingResult(
                success=False,
                error_message=str(e),
                processing_time_ms=self._elapsed_ms(start_time),
            )
    
    def _create_prediction(
        self,
        api_key: str,
        image_data: str,
        prompt: str,
    ) -> Optional[str]:
        """Create a prediction on Replicate."""
        headers = {
            "Authorization": f"Token {api_key}",
            "Content-Type": "application/json",
        }
        
        payload = {
            "version": self._model_version.split(":")[-1] if ":" in self._model_version else self._model_version,
            "input": {
                "image": image_data,
                "prompt": prompt,
                "num_outputs": 1,
            },
        }
        
        with httpx.Client(timeout=30.0) as client:
            response = client.post(
                self.REPLICATE_API_URL,
                headers=headers,
                json=payload,
            )
            
            if response.status_code != 201:
                logger.error(
                    "Failed to create prediction",
                    status_code=response.status_code,
                    response=response.text,
                )
                return None
            
            data = response.json()
            return data.get("id")
    
    def _wait_for_prediction(
        self,
        api_key: str,
        prediction_id: str,
    ) -> Optional[str]:
        """Poll for prediction completion."""
        headers = {"Authorization": f"Token {api_key}"}
        url = f"{self.REPLICATE_API_URL}/{prediction_id}"
        
        start_time = time.time()
        
        with httpx.Client(timeout=30.0) as client:
            while (time.time() - start_time) < self._timeout:
                response = client.get(url, headers=headers)
                
                if response.status_code != 200:
                    logger.error("Failed to get prediction status", status_code=response.status_code)
                    return None
                
                data = response.json()
                status = data.get("status")
                
                if status == "succeeded":
                    output = data.get("output")
                    if isinstance(output, list) and output:
                        return output[0]
                    return output
                
                if status in ("failed", "canceled"):
                    error = data.get("error", "Unknown error")
                    logger.error("Prediction failed", error=error)
                    return None
                
                # Wait before polling again
                time.sleep(2)
        
        logger.error("Prediction timed out", prediction_id=prediction_id)
        return None
    
    def _download_result(self, url: str, output_path: str) -> None:
        """Download result image from URL."""
        with httpx.Client(timeout=60.0) as client:
            response = client.get(url)
            response.raise_for_status()
            
            with open(output_path, "wb") as f:
                f.write(response.content)
    
    def _elapsed_ms(self, start_time: float) -> int:
        """Calculate elapsed time in milliseconds."""
        return int((time.time() - start_time) * 1000)
    
    def health_check(self) -> bool:
        """Check if Replicate API is accessible."""
        try:
            api_key = self._get_api_key()
            headers = {"Authorization": f"Token {api_key}"}
            
            with httpx.Client(timeout=10.0) as client:
                response = client.get(
                    "https://api.replicate.com/v1/models",
                    headers=headers,
                )
                return response.status_code == 200
        except Exception as e:
            logger.error("Health check failed", error=str(e))
            return False
    
    @property
    def provider_name(self) -> str:
        """Return provider name."""
        return "replicate"

