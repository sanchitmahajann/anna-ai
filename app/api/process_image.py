"""
Image processing API endpoint.

Handles the /process-image POST endpoint for image transformation.
Pipeline: Input → Gemini Analysis → NanoBanana Generation → Output
"""

import os
import uuid
import time
import tempfile
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from pydantic import BaseModel

from app.config import get_config
from app.services import GCSService, GeminiAnalyzer, ImageProcessorFactory
from app.utils import (
    get_logger,
    set_request_context,
    clear_request_context,
    ImageValidator,
    get_file_extension,
)

logger = get_logger(__name__)
router = APIRouter()


class ProcessImageResponse(BaseModel):
    """Successful image processing response."""
    
    image_url: str
    analysis: Optional[dict] = None


class ErrorResponse(BaseModel):
    """Error response model."""
    
    error: str


class ImageProcessingCoordinator:
    """
    Coordinates the image processing workflow.
    
    Pipeline: Validate → Upload → Gemini Analysis → NanoBanana Generation → Store → Respond
    """
    
    def __init__(self):
        self._validator = ImageValidator()
        self._gcs_service = GCSService()
        self._gemini = GeminiAnalyzer()
        self._processor = ImageProcessorFactory.create("nanobanana")
        self._config = get_config()
    
    async def process(
        self,
        request_id: str,
        file_content: bytes,
        file_name: str,
        content_type: str,
        include_analysis: bool = False,
    ) -> tuple[str, Optional[dict]]:
        """
        Process an uploaded image through the AI pipeline.
        
        Args:
            request_id: Unique request identifier.
            file_content: Raw image bytes.
            file_name: Original filename.
            content_type: Declared MIME type.
            include_analysis: Whether to include analysis in response.
        
        Returns:
            Tuple of (output_url, analysis_dict or None).
        
        Raises:
            HTTPException: On validation or processing errors.
        """
        start_time = time.time()
        temp_files = []
        
        try:
            # Step 1: Validate the image
            validation = self._validator.validate(file_content, content_type)
            
            if not validation.is_valid:
                logger.warning(
                    "Image validation failed",
                    error=validation.error_message,
                    file_size=validation.file_size_bytes,
                )
                raise HTTPException(status_code=400, detail=validation.error_message)
            
            logger.info(
                "Image validated",
                detected_type=validation.detected_mime_type,
                file_size=validation.file_size_bytes,
            )
            
            # Determine file extension
            extension = get_file_extension(validation.detected_mime_type or content_type)
            
            # Create temp paths
            input_path = self._create_temp_path(request_id, "input", extension)
            output_path = self._create_temp_path(request_id, "output", extension)
            temp_files.extend([input_path, output_path])
            
            # Save input to temp file
            self._save_to_temp(file_content, input_path)
            
            # Step 2: Upload input to GCS
            input_blob_name = f"inputs/{request_id}{extension}"
            self._gcs_service.upload_file(
                input_path,
                input_blob_name,
                validation.detected_mime_type,
            )
            
            # Step 3: Analyze with Gemini
            logger.info("Starting Gemini analysis")
            analysis = self._gemini.analyze(input_path)
            
            logger.info(
                "Gemini analysis complete",
                subject=analysis.subject,
                category=analysis.category,
                style=analysis.style_recommendation,
                backdrop=analysis.backdrop_type,
            )
            
            # Step 4: Generate with NanoBanana using Gemini's prompt
            logger.info("Starting NanoBanana image generation")
            result = self._processor.process(
                input_image_path=input_path,
                prompt=analysis.generated_prompt,
                output_path=output_path,
            )
            
            if not result.success:
                logger.error(
                    "Image generation failed",
                    error=result.error_message,
                    processing_time_ms=result.processing_time_ms,
                )
                raise HTTPException(
                    status_code=500,
                    detail=f"Image generation failed: {result.error_message}",
                )
            
            # Step 5: Upload output to GCS
            output_blob_name = f"outputs/{request_id}{extension}"
            self._gcs_service.upload_file(
                output_path,
                output_blob_name,
                validation.detected_mime_type,
            )
            
            # Step 6: Generate public URL for output (bucket is public-read)
            output_url = self._gcs_service.get_public_url(output_blob_name)
            
            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.info(
                "Image processing completed",
                total_time_ms=elapsed_ms,
                generation_time_ms=result.processing_time_ms,
                input_size=validation.file_size_bytes,
            )
            
            # Prepare analysis dict if requested
            analysis_dict = None
            if include_analysis:
                analysis_dict = {
                    "subject": analysis.subject,
                    "category": analysis.category,
                    "style": analysis.style_recommendation,
                    "backdrop": analysis.backdrop_type,
                    "lighting": analysis.lighting_suggestion,
                    "prompt_used": analysis.generated_prompt,
                }
            
            return output_url, analysis_dict
            
        finally:
            # Cleanup temp files
            self._cleanup_temp_files(temp_files)
    
    def _create_temp_path(self, request_id: str, prefix: str, extension: str) -> str:
        """Create a temporary file path."""
        return os.path.join(tempfile.gettempdir(), f"{prefix}_{request_id}{extension}")
    
    def _save_to_temp(self, content: bytes, path: str) -> None:
        """Save bytes to a temporary file."""
        with open(path, "wb") as f:
            f.write(content)
    
    def _cleanup_temp_files(self, paths: list[str]) -> None:
        """Remove temporary files."""
        for path in paths:
            try:
                if os.path.exists(path):
                    os.remove(path)
                    logger.debug("Cleaned up temp file", path=path)
            except Exception as e:
                logger.warning("Failed to cleanup temp file", path=path, error=str(e))


# Singleton coordinator
_coordinator: Optional[ImageProcessingCoordinator] = None


def get_coordinator() -> ImageProcessingCoordinator:
    """Get or create the coordinator instance."""
    global _coordinator
    if _coordinator is None:
        _coordinator = ImageProcessingCoordinator()
    return _coordinator


@router.post(
    "/process-image",
    response_model=ProcessImageResponse,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid request"},
        500: {"model": ErrorResponse, "description": "Processing error"},
    },
    summary="Process product image",
    description="Upload a product image to transform it into a marketable e-commerce photo using Gemini + NanoBanana AI pipeline.",
)
async def process_image(
    image: UploadFile = File(..., description="Product image to process"),
    include_analysis: bool = Form(False, description="Include Gemini analysis in response"),
) -> ProcessImageResponse:
    """
    Process an uploaded image and return the transformed result URL.
    
    Pipeline:
    1. Gemini analyzes image to understand subject and context
    2. Gemini generates optimized prompt (backdrop, lighting, style)
    3. NanoBanana generates marketable product image
    
    Accepts JPEG, PNG, or WebP images up to 5MB.
    Returns a signed GCS URL valid for 24 hours.
    """
    request_id = str(uuid.uuid4())
    set_request_context(request_id)
    
    try:
        logger.info(
            "Received image processing request",
            filename=image.filename,
            content_type=image.content_type,
        )
        
        # Read file content
        file_content = await image.read()
        
        coordinator = get_coordinator()
        output_url, analysis = await coordinator.process(
            request_id=request_id,
            file_content=file_content,
            file_name=image.filename or "image",
            content_type=image.content_type or "application/octet-stream",
            include_analysis=include_analysis,
        )
        
        return ProcessImageResponse(image_url=output_url, analysis=analysis)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Unexpected error in process_image", error=str(e))
        raise HTTPException(status_code=500, detail="Internal server error")
    finally:
        clear_request_context()
