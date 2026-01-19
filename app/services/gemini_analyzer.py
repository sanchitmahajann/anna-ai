"""
Gemini Vision service for image analysis.

Analyzes product images to understand context and generate
appropriate prompts for image generation.
"""

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import google.generativeai as genai

from app.config import get_config
from app.services.secret_manager import SecretManagerService
from app.utils import get_logger

logger = get_logger(__name__)


@dataclass
class ImageAnalysis:
    """Result of Gemini image analysis."""
    
    subject: str
    category: str
    style_recommendation: str
    backdrop_type: str
    lighting_suggestion: str
    color_palette: str
    additional_context: str
    generated_prompt: str


class GeminiAnalyzer:
    """
    Analyzes product images using Google Gemini Vision.
    
    Extracts context and generates optimized prompts for
    image generation models.
    """
    
    ANALYSIS_PROMPT = """Analyze these input images (a sketch and a fabric swatch) and provide detailed context for creating a high-quality fashion photograph.
    
    1. Analyze the SKETCH to understand the garment design, cut, silhouette, and details.
    2. Analyze the FABRIC SWATCH to understand the material's texture, weight, drape, pattern, and color. PAY SPECIAL ATTENTION to the fabric pattern, motif size, and intricacy.
    3. detailed context for a "lifestyle" photo where this specific garment is worn by a model.
    
    Respond in JSON format with these exact fields:
    {
        "subject": "Detailed description of the garment design combined with the fabric properties found in the swatch (e.g., 'A floor-length A-line gown made of emerald green silk satin with a high slit'). Describe the fabric pattern in detail.",
        "category": "Apparel category",
        "style_recommendation": "Aesthetic style (e.g., 'elegant evening wear', 'bohemian chic')",
        "suggested_model": "Description of a suitable model to wear this specific design",
        "suggested_setting": "A specific, realistic environment that complements the outfit",
        "lighting_suggestion": "Lighting mood",
        "color_palette": "Complementary colors based on the fabric",
        "additional_context": "Any specific details about how the fabric should drape or behave, and emphasizing the importance of preserving the fabric's specific pattern."
    }"""

    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize Gemini analyzer.
        
        Args:
            api_key: Gemini API key. If None, loads from Secret Manager.
        """
        self._api_key = api_key
        self._model: Optional[genai.GenerativeModel] = None
        self._secret_service: Optional[SecretManagerService] = None
    
    def _get_api_key(self) -> str:
        """Get API key, loading from Secret Manager if needed."""
        if self._api_key:
            return self._api_key
        
        if self._secret_service is None:
            self._secret_service = SecretManagerService()
        
        config = get_config()
        self._api_key = self._secret_service.get_secret(config.gemini.secret_name)
        return self._api_key
    
    def _get_model(self) -> genai.GenerativeModel:
        """Get or create Gemini model instance."""
        if self._model is None:
            api_key = self._get_api_key()
            genai.configure(api_key=api_key)
            config = get_config()
            self._model = genai.GenerativeModel(config.gemini.analysis_model)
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
    
    def analyze(self, inputs: dict[str, str]) -> ImageAnalysis:
        """
        Analyze input images (sketch + fabric) and extract context.
        
        Args:
            inputs: Dictionary of input paths (e.g. {'sketch': ..., 'fabric': ...}).
        
        Returns:
            ImageAnalysis with extracted context and generated prompt.
        """
        logger.info("Analyzing images with Gemini", input_keys=list(inputs.keys()))
        
        model = self._get_model()
        
        # Prepare content parts
        content = [self.ANALYSIS_PROMPT]
        
        # Add all input images
        for name, path in inputs.items():
            if path:
                image_data = self._load_image(path)
                content.append(f"Image ({name}):")
                content.append({"inline_data": image_data})
        
        # Generate analysis
        response = model.generate_content(content)
        
        # Parse JSON response
        response_text = response.text.strip()
        
        # Handle markdown code blocks
        if response_text.startswith("```"):
            lines = response_text.split("\n")
            response_text = "\n".join(lines[1:-1])
        
        try:
            analysis_data = json.loads(response_text)
        except json.JSONDecodeError as e:
            logger.error("Failed to parse Gemini response", error=str(e), response=response_text)
            # Fallback to defaults
            analysis_data = self._default_analysis()
        
        # Generate the final prompt for image generation
        generated_prompt = self._build_generation_prompt(analysis_data)
        
        analysis = ImageAnalysis(
            subject=analysis_data.get("subject", "product"),
            category=analysis_data.get("category", "general"),
            style_recommendation=analysis_data.get("style_recommendation", "professional"),
            backdrop_type=analysis_data.get("suggested_setting", "clean studio background"),
            lighting_suggestion=analysis_data.get("lighting_suggestion", "soft lighting"),
            color_palette=analysis_data.get("color_palette", "neutral"),
            additional_context=analysis_data.get("additional_context", ""),
            generated_prompt=generated_prompt,
        )
        
        logger.info(
            "Image analysis complete",
            subject=analysis.subject,
            category=analysis.category,
            style=analysis.style_recommendation,
        )
        
        return analysis
    
    def _build_generation_prompt(self, analysis: dict) -> str:
        """Build optimized prompt for image generation."""
        subject = analysis.get("subject", "product")
        model = analysis.get("suggested_model", "a professional model")
        setting = analysis.get("suggested_setting", "a professional studio setting")
        lighting = analysis.get("lighting_suggestion", "soft professional lighting")
        style = analysis.get("style_recommendation", "high-end editorial")
        context = analysis.get("additional_context", "")
        
        # Structured prompt based on "Nano Banana Pro" best practices and user request
        prompt = f"""You have a product photo. Do not change the details of the product. Imagine it on a model.
        
        Displaying this product: {subject}.
        
        SCENE DESCRIPTION:
        Featured on {model}, positioned in {setting}.
        The scene uses {lighting} to highlight the product details.
        
        STYLE:
        {style} aesthetic. {context}
        
        TECHNICAL DETAILS:
        Photorealistic, 8k resolution, highly detailed, shot on 85mm lens, f/1.8 aperture for depth of field.
        Final photo shall be used for marketing purposes of this product.
        No text, no watermarks, no distortions."""
        
        return prompt
    
    def _default_analysis(self) -> dict:
        """Return default analysis when parsing fails."""
        return {
            "subject": "product",
            "category": "general",
            "style_recommendation": "modern minimalist",
            "suggested_model": "a model suitable for the product",
            "suggested_setting": "clean studio background",
            "lighting_suggestion": "soft studio lighting",
            "color_palette": "neutral tones",
            "additional_context": "",
        }
