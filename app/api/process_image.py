"""
Image processing API endpoint.

Handles the /process-image POST endpoint for image transformation.
"""

import os
import uuid
import time
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, File, Form, UploadFile, HTTPException
from pydantic import BaseModel

from app.config import get_config
from app.services import GCSService, ImageProcessorFactory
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


class ErrorResponse(BaseModel):
    """Error response model."""
    
    error: str


class ImageProcessingCoordinator:
    """
    Coordinates the image processing workflow.
    
    Manages the flow: validate → upload → process → store → respond.
    """
    
    def __init__(self):
        self._validator = ImageValidator()
        self._gcs_service = GCSService()
        self._processor = ImageProcessorFactory.create()
        self._config = get_config()
    
    async def process(
        self,
        request_id: str,
        file_content: bytes,
        file_name: str,
        content_type: str,
        prompt: Optional[str] = None,
    ) -> str:
        """
        Process an uploaded image through the AI pipeline.
        
        Args:
            request_id: Unique request identifier.
            file_content: Raw image bytes.
            file_name: Original filename.
            content_type: Declared MIME type.
            prompt: Optional custom prompt.
        
        Returns:
            URL to the processed image.
        
        Raises:
            HTTPException: On validation or processing errors.
        """
        start_time = time.time()
        temp_files = []
        
        try:
            # Validate the image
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
            
            # Upload input to GCS
            input_blob_name = f"inputs/{request_id}{extension}"
            self._gcs_service.upload_file(
                input_path,
                input_blob_name,
                validation.detected_mime_type,
            )
            
            # Process the image
            effective_prompt = prompt or self._config.image_processing.default_prompt
            
            result = self._processor.process(
                input_image_path=input_path,
                prompt=effective_prompt,
                output_path=output_path,
            )
            
            if not result.success:
                logger.error(
                    "Image processing failed",
                    error=result.error_message,
                    processing_time_ms=result.processing_time_ms,
                )
                raise HTTPException(
                    status_code=500,
                    detail=f"Image processing failed: {result.error_message}",
                )
            
            # Upload output to GCS
            output_blob_name = f"outputs/{request_id}{extension}"
            self._gcs_service.upload_file(
                output_path,
                output_blob_name,
                validation.detected_mime_type,
            )
            
            # Generate signed URL for output
            output_url = self._gcs_service.generate_signed_url(output_blob_name)
            
            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.info(
                "Image processing completed",
                total_time_ms=elapsed_ms,
                ai_processing_time_ms=result.processing_time_ms,
                input_size=validation.file_size_bytes,
            )
            
            return output_url
            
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
    description="Upload a product image to transform it into a marketable e-commerce photo.",
)
async def process_image(
    image: UploadFile = File(..., description="Product image to process"),
    prompt: Optional[str] = Form(None, description="Custom transformation prompt"),
) -> ProcessImageResponse:
    """
    Process an uploaded image and return the transformed result URL.
    
    - Accepts JPEG, PNG, or WebP images up to 5MB
    - Returns a signed GCS URL valid for 24 hours
    """
    request_id = str(uuid.uuid4())
    set_request_context(request_id)
    
    try:
        logger.info(
            "Received image processing request",
            filename=image.filename,
            content_type=image.content_type,
            has_custom_prompt=prompt is not None,
        )
        
        # Read file content
        file_content = await image.read()
        
        coordinator = get_coordinator()
        output_url = await coordinator.process(
            request_id=request_id,
            file_content=file_content,
            file_name=image.filename or "image",
            content_type=image.content_type or "application/octet-stream",
            prompt=prompt,
        )
        
        return ProcessImageResponse(image_url=output_url)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Unexpected error in process_image", error=str(e))
        raise HTTPException(status_code=500, detail="Internal server error")
    finally:
        clear_request_context()

