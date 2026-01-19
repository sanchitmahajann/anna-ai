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
        files: dict[str, tuple[bytes, str, str]], # name -> (content, filename, content_type)
        include_analysis: bool = False,
    ) -> tuple[str, Optional[dict]]:
        """
        Process uploaded images through the AI pipeline.
        
        Args:
            request_id: Unique request identifier.
            files: Dictionary of inputs mapping name to (content, filename, content_type).
            include_analysis: Whether to include analysis in response.
        
        Returns:
            Tuple of (output_url, analysis_dict or None).
        """
        start_time = time.time()
        temp_files = []
        input_paths = {}
        
        try:
            # Step 1: Validate and save all inputs
            for name, (content, filename, content_type) in files.items():
                if not content:
                    continue
                    
                validation = self._validator.validate(content, content_type)
                
                if not validation.is_valid:
                    logger.warning(
                        f"Image validation failed for {name}",
                        error=validation.error_message,
                        file_size=validation.file_size_bytes,
                    )
                    raise HTTPException(status_code=400, detail=f"Invalid {name}: {validation.error_message}")
                
                # Determine extension and create temp path
                extension = get_file_extension(validation.detected_mime_type or content_type)
                input_path = self._create_temp_path(request_id, f"input_{name}", extension)
                temp_files.append(input_path)
                
                # Save to temp
                self._save_to_temp(content, input_path)
                input_paths[name] = input_path
                
                # Upload to GCS
                input_blob_name = f"inputs/{request_id}_{name}{extension}"
                self._gcs_service.upload_file(
                    input_path,
                    input_blob_name,
                    validation.detected_mime_type,
                )

            if "sketch" not in input_paths or "fabric" not in input_paths:
                raise HTTPException(status_code=400, detail="Both sketch and fabric images are required")
            
            # Step 2: Analyze with Gemini (Sketch + Fabric)
            logger.info("Starting Gemini analysis")
            analysis = self._gemini.analyze(input_paths)
            
            logger.info(
                "Gemini analysis complete",
                subject=analysis.subject,
                style=analysis.style_recommendation,
            )
            
            # Step 3: Generate with NanoBanana
            output_extension = ".png" # output format
            output_path = self._create_temp_path(request_id, "output", output_extension)
            temp_files.append(output_path)
            
            logger.info("Starting NanoBanana image generation")
            result = self._processor.process(
                inputs=input_paths,
                prompt=analysis.generated_prompt,
                output_path=output_path,
            )
            
            if not result.success:
                raise HTTPException(
                    status_code=500,
                    detail=f"Image generation failed: {result.error_message}",
                )
            
            # Step 4: Upload output to GCS
            output_blob_name = f"outputs/{request_id}{output_extension}"
            self._gcs_service.upload_file(
                output_path,
                output_blob_name,
                "image/png",
            )
            
            # Step 5: Generate public URL
            output_url = self._gcs_service.get_public_url(output_blob_name)
            
            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.info(
                "Image processing completed",
                total_time_ms=elapsed_ms,
                generation_time_ms=result.processing_time_ms,
            )
            
            # Prepare analysis dict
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
            except Exception:
                pass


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
    summary="Process product design",
    description="Generate a realistic fashion image from a sketch and fabric swatch, with optional virtual try-on.",
)
async def process_image(
    sketch: UploadFile = File(..., description="Sketch of the design"),
    fabric: UploadFile = File(..., description="Fabric swatch image"),
    user_image: Optional[UploadFile] = File(None, description="Optional photo of user for virtual try-on"),
    include_analysis: bool = Form(False, description="Include Gemini analysis in response"),
) -> ProcessImageResponse:
    """
    Process sketch and fabric to generate a realistic fashion image.
    """
    request_id = str(uuid.uuid4())
    set_request_context(request_id)
    
    try:
        logger.info(
            "Received processing request",
            sketch_name=sketch.filename,
            fabric_name=fabric.filename,
            has_user_image=bool(user_image),
        )
        
        # Read file contents
        files = {
            "sketch": (await sketch.read(), sketch.filename, sketch.content_type),
            "fabric": (await fabric.read(), fabric.filename, fabric.content_type),
        }
        
        if user_image:
            files["user_image"] = (await user_image.read(), user_image.filename, user_image.content_type)
        
        coordinator = get_coordinator()
        output_url, analysis = await coordinator.process(
            request_id=request_id,
            files=files,
            include_analysis=include_analysis,
        )
        
        return ProcessImageResponse(image_url=output_url, analysis=analysis)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Unexpected error in process_image", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        clear_request_context()
