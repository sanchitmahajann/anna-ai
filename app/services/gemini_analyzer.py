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
    
    ANALYSIS_PROMPT = """Analyze this product image and provide detailed context for creating a professional e-commerce photo.

Respond in JSON format with these exact fields:
{
    "subject": "Brief description of the product (e.g., 'red leather handbag', 'wooden dining table')",
    "category": "Product category (e.g., 'fashion', 'furniture', 'electronics', 'jewelry', 'food')",
    "style_recommendation": "Recommended style (e.g., 'modern minimalist', 'luxury', 'rustic', 'traditional Indian', 'contemporary')",
    "backdrop_type": "Suggested backdrop (e.g., 'clean white', 'gradient gray', 'lifestyle setting', 'traditional fabric', 'marble surface')",
    "lighting_suggestion": "Lighting style (e.g., 'soft studio lighting', 'dramatic shadows', 'natural daylight', 'warm ambient')",
    "color_palette": "Complementary colors for the scene (e.g., 'neutral tones', 'warm earth colors', 'cool blues')",
    "additional_context": "Any cultural, seasonal, or market-specific considerations"
}

Be specific and consider:
- The product's apparent target market
- Cultural context (especially for Indian market if applicable)
- Whether the product suits modern or traditional aesthetics
- Optimal presentation for e-commerce conversion"""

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
    
    def analyze(self, image_path: str) -> ImageAnalysis:
        """
        Analyze a product image and extract context.
        
        Args:
            image_path: Path to the image file.
        
        Returns:
            ImageAnalysis with extracted context and generated prompt.
        """
        logger.info("Analyzing image with Gemini", image_path=image_path)
        
        model = self._get_model()
        image_data = self._load_image(image_path)
        
        # Create image part for Gemini
        image_part = {
            "inline_data": image_data
        }
        
        # Generate analysis
        response = model.generate_content([self.ANALYSIS_PROMPT, image_part])
        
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
            style_recommendation=analysis_data.get("style_recommendation", "modern minimalist"),
            backdrop_type=analysis_data.get("backdrop_type", "clean white"),
            lighting_suggestion=analysis_data.get("lighting_suggestion", "soft studio lighting"),
            color_palette=analysis_data.get("color_palette", "neutral tones"),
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
        backdrop = analysis.get("backdrop_type", "clean white background")
        lighting = analysis.get("lighting_suggestion", "soft studio lighting")
        style = analysis.get("style_recommendation", "professional")
        colors = analysis.get("color_palette", "neutral tones")
        
        prompt = f"""Professional e-commerce product photograph of {subject}.
{style} aesthetic with {backdrop}.
{lighting}, {colors} color scheme.
Sharp focus on the product, realistic soft shadow beneath.
High-quality commercial photography, no text, no watermark, no added branding.
Clean, marketable product image ready for online store."""
        
        return prompt
    
    def _default_analysis(self) -> dict:
        """Return default analysis when parsing fails."""
        return {
            "subject": "product",
            "category": "general",
            "style_recommendation": "modern minimalist",
            "backdrop_type": "clean white background",
            "lighting_suggestion": "soft studio lighting",
            "color_palette": "neutral tones",
            "additional_context": "",
        }
