"""
Application configuration module.

Loads configuration from environment variables and GCP Secret Manager.
Single responsibility: centralized configuration management.
"""

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional


@dataclass(frozen=True)
class GCPConfig:
    """Google Cloud Platform configuration."""
    
    project_id: str
    bucket_name: str


@dataclass(frozen=True)
class GeminiConfig:
    """Gemini API configuration (used for both analysis and image generation)."""
    
    secret_name: str
    analysis_model: str
    image_model: str


@dataclass(frozen=True)
class ImageProcessingConfig:
    """Image processing settings."""
    
    max_file_size_bytes: int
    allowed_mime_types: tuple[str, ...]
    processing_timeout_seconds: int


@dataclass(frozen=True)
class AppConfig:
    """Root application configuration."""
    
    gcp: GCPConfig
    gemini: GeminiConfig
    image_processing: ImageProcessingConfig
    debug: bool


ALLOWED_MIME_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


def _get_env(key: str, default: Optional[str] = None) -> str:
    """Get environment variable or raise if required and missing."""
    value = os.getenv(key, default)
    if value is None:
        raise EnvironmentError(f"Required environment variable '{key}' is not set")
    return value


@lru_cache(maxsize=1)
def get_config() -> AppConfig:
    """
    Load and cache application configuration.
    
    Uses lru_cache to ensure config is loaded only once.
    """
    gcp_config = GCPConfig(
        project_id=_get_env("GCP_PROJECT_ID"),
        bucket_name=_get_env("GCS_BUCKET_NAME"),
    )
    
    # Single Gemini config for both analysis and image generation (NanoBanana)
    gemini_config = GeminiConfig(
        secret_name=_get_env("GEMINI_API_SECRET_NAME", "gemini-api-key"),
        analysis_model=_get_env("GEMINI_ANALYSIS_MODEL", "gemini-1.5-flash"),
        image_model=_get_env("GEMINI_IMAGE_MODEL", "gemini-2.0-flash-exp"),
    )
    
    image_config = ImageProcessingConfig(
        max_file_size_bytes=int(_get_env("MAX_FILE_SIZE_BYTES", str(MAX_FILE_SIZE_BYTES))),
        allowed_mime_types=ALLOWED_MIME_TYPES,
        processing_timeout_seconds=int(_get_env("PROCESSING_TIMEOUT_SECONDS", "300")),
    )
    
    return AppConfig(
        gcp=gcp_config,
        gemini=gemini_config,
        image_processing=image_config,
        debug=_get_env("DEBUG", "false").lower() == "true",
    )
