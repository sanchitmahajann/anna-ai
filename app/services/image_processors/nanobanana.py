"""
NanoBanana (Gemini Image Generation) implementation.

Uses Google's Gemini image generation models (internally called NanoBanana)
for product photo transformation.
"""

import base64
import time
from pathlib import Path
from typing import Optional

import google.generativeai as genai
from google.generativeai.types import HarmCategory, HarmBlockThreshold

from app.services.image_processors.base import ImageProcessor, ProcessingResult
from app.services.secret_manager import SecretManagerService
from app.utils import get_logger
from app.config import get_config

logger = get_logger(__name__)


class NanoBananaProcessor(ImageProcessor):
    """
    Image processor using Google Gemini's image generation.
    
    NanoBanana is Google's internal name for Gemini image generation models.
    This uses the Gemini API to generate professional product photos.
    """
    
    def __init__(
        self,
        api_key: Optional[str] = None,
        timeout_seconds: Optional[int] = None,
    ):
        """
        Initialize NanoBanana (Gemini Image) processor.
        
        Args:
            api_key: Gemini API key. If None, loads from Secret Manager.
            timeout_seconds: Processing timeout in seconds.
        """
        config = get_config()
        
        self._api_key = api_key
        self._timeout = timeout_seconds or config.image_processing.processing_timeout_seconds
        self._model: Optional[genai.GenerativeModel] = None
        self._secret_service: Optional[SecretManagerService] = None
    
    def _get_api_key(self) -> str:
        """Get API key, loading from Secret Manager if needed."""
        if self._api_key:
            return self._api_key
        
        if self._secret_service is None:
            self._secret_service = SecretManagerService()
        
        config = get_config()
        # Use the same Gemini API key for image generation
        self._api_key = self._secret_service.get_secret(config.gemini.secret_name)
        return self._api_key
    
    def _get_model(self) -> genai.GenerativeModel:
        """Get or create Gemini model instance."""
        if self._model is None:
            api_key = self._get_api_key()
            genai.configure(api_key=api_key)
            config = get_config()
            self._model = genai.GenerativeModel(config.gemini.image_model)
        return self._model
    
    def _load_image(self, image_path: str) -> dict:
        """Load image for Gemini API."""
        path = Path(image_path)
        suffix = path.suffix.lower()
        
        mime_types = {
            ".jpg": "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png": "image/png",
            ".webp": "image/webp",
        }
        
        mime_type = mime_types.get(suffix, "image/jpeg")
        
        with open(image_path, "rb") as f:
            image_data = f.read()
        
        return {
            "mime_type": mime_type,
            "data": base64.b64encode(image_data).decode("utf-8"),
        }
    
    def process(
        self,
        inputs: dict[str, str],
        prompt: str,
        output_path: str,
    ) -> ProcessingResult:
        """
        Process images using Gemini's image generation.
        
        Args:
            inputs: Dictionary of input names to paths (e.g., {'sketch': ..., 'fabric': ...}).
            prompt: Transformation prompt (from Gemini analysis).
            output_path: Path for output image.
        
        Returns:
            ProcessingResult with status and output path.
        """
        start_time = time.time()
        
        try:
            model = self._get_model()
            
            # Prepare content parts
            content_parts = []
            
            # Add prompt first
            # Prepare generation prompt based on input type
            if "sketch" in inputs:
                # V2: Design Mode
                generation_prompt = f"""Generate a photorealistic professional fashion image based on the provided inputs.
            
CONTEXT & INSTRUCTIONS:
{prompt}

INPUTS PROVIDED:
- A sketch of the design (Input 'sketch')
- A fabric swatch to be used (Input 'fabric')
- (Optional) A person to wear the design (Input 'user_image')

TASK:
1. **DRESS DESIGN**: Create a photorealistic gown matching the sketch's design exactly (cut, silhouette, details).
2. **FABRIC**: Render the gown using the texture, pattern, and material properties of the provided fabric swatch. **MAXIMUM DETAIL**: The fabric pattern in the final image MUST visually match the input swatch exactly in scale, motif, and intricacy.
3. **FIGURE & FACE**: 
    - **IF 'user_image' IS PROVIDED**: You MUST dress that specific person in the generated gown. Replicate their exact body figure, pose, and facial features. **Do NOT use the figure from the sketch.** The sketch is for the DRESS DESIGN only. The 'user_image' is the absolute reference for the PERSON's body and face. **Enhance facial details** for a high-quality likeness.
    - **IF NO 'user_image'**: Generate a professional model suitable for the outfit.
4. **QUALITY**: The final image must be a high-quality, professional studio photograph, 8k resolution.

Output only the final generated image."""
            elif "pallu" in inputs:
                # V3: Saree Mode
                generation_prompt = f"""Generate a photorealistic professional fashion marketing photograph of a saree based on the provided inputs.

CONTEXT & INSTRUCTIONS:
{prompt}

INPUTS PROVIDED:
- Pallu fabric swatch (Input 'pallu')
- Body fabric swatch (Input 'body_fabric')
- Blouse fabric swatch (Input 'blouse')

TASK:
1. **SAREE COMPOSITION**: Create a complete saree ensemble using the provided fabric swatches.
2. **FABRIC ACCURACY**: 
    - Use the 'pallu' swatch for the decorative end piece draped over the shoulder.
    - Use the 'body_fabric' swatch for the main drape and pleats.
    - Use the 'blouse' swatch for the fitted top.
    - **CRITICAL**: The patterns, textures, and colors from all swatches MUST be accurately represented in the final garment.
3. **MODEL & STYLING**: Showcase the saree on an elegant Indian model with professional styling.
4. **QUALITY**: High-quality, professional studio photograph, 8k resolution.

Output only the final generated image."""
            else:
                # V1: Product Mode
                generation_prompt = f"""Transform this product image into a professional e-commerce photograph.

CONTEXT & INSTRUCTIONS:
{prompt}

TASK:
1. Keep the product details exactly as shown in the input image.
2. Place it in the suggested setting with the suggested model/lighting.
3. Ensure high realism 8k resolution.
4. Output only the transformed image."""
            
            content_parts.append(generation_prompt)
            
            # Add all input images
            for name, path in inputs.items():
                if path:
                    image_data = self._load_image(path)
                    content_parts.append({"inline_data": image_data})
                    logger.debug(f"Added input image: {name}", path=path)

            config = get_config()
            logger.info(
                "Generating image with Gemini",
                model=config.gemini.image_model,
                prompt_length=len(generation_prompt),
                input_count=len(inputs),
            )
            
            # Configure safety settings to allow product images
            safety_settings = {
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
            }
            
            # Generate image - Gemini 2.0 Flash Exp returns images as inline_data
            # Note: response_mime_type only supports text types, not image/*
            response = model.generate_content(
                content_parts,
                safety_settings=safety_settings,
            )
            
            # Extract generated image
            if response.candidates and len(response.candidates) > 0:
                candidate = response.candidates[0]
                
                # Log what parts we received
                parts_info = []
                for i, part in enumerate(candidate.content.parts):
                    part_type = type(part).__name__
                    has_inline = hasattr(part, 'inline_data') and part.inline_data
                    has_text = hasattr(part, 'text') and part.text
                    parts_info.append(f"part{i}: type={part_type}, inline_data={has_inline}, text={has_text}")
                
                logger.info("Response parts", parts=parts_info)
                
                # Check for image in response - look for inline_data
                for part in candidate.content.parts:
                    if hasattr(part, 'inline_data') and part.inline_data:
                        inline_data = part.inline_data
                        
                        # Get the raw data - may be bytes or base64 encoded
                        if hasattr(inline_data, 'data'):
                            raw_data = inline_data.data
                            # Check if it's already bytes or needs decoding
                            if isinstance(raw_data, bytes):
                                image_bytes = raw_data
                            else:
                                image_bytes = base64.b64decode(raw_data)
                        else:
                            logger.error("inline_data has no 'data' attribute")
                            continue
                        
                        # Save the generated image
                        with open(output_path, "wb") as f:
                            f.write(image_bytes)
                        
                        elapsed_ms = self._elapsed_ms(start_time)
                        logger.info(
                            "Image generation complete",
                            processing_time_ms=elapsed_ms,
                            output_size=len(image_bytes),
                            mime_type=getattr(inline_data, 'mime_type', 'unknown'),
                        )
                        
                        return ProcessingResult(
                            success=True,
                            output_path=output_path,
                            processing_time_ms=elapsed_ms,
                        )
            
            # If no image was generated, return error
            error_msg = "No image generated in response"
            if response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, 'finish_reason'):
                    error_msg = f"Generation stopped: {candidate.finish_reason}"
            
            logger.error("Image generation failed", error=error_msg)
            return ProcessingResult(
                success=False,
                error_message=error_msg,
                processing_time_ms=self._elapsed_ms(start_time),
            )
            
        except Exception as e:
            logger.error("Image generation error", error=str(e))
            return ProcessingResult(
                success=False,
                error_message=str(e),
                processing_time_ms=self._elapsed_ms(start_time),
            )
    
    def _elapsed_ms(self, start_time: float) -> int:
        """Calculate elapsed time in milliseconds."""
        return int((time.time() - start_time) * 1000)
    
    def health_check(self) -> bool:
        """Check if Gemini API is accessible."""
        try:
            model = self._get_model()
            # Simple test to verify API is working
            response = model.generate_content("Say 'OK'")
            return response is not None
        except Exception as e:
            logger.error("Health check failed", error=str(e))
            return False
    
    @property
    def provider_name(self) -> str:
        """Return provider name."""
        return "nanobanana"
