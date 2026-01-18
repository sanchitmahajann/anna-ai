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
class SecurityConfig:
    """Security and access control settings."""
    
    require_auth: bool
    api_key_secret_name: str
    allowed_origins: tuple[str, ...]
    rate_limit_per_minute: int


@dataclass(frozen=True)
class AppConfig:
    """Root application configuration."""
    
    gcp: GCPConfig
    gemini: GeminiConfig
    image_processing: ImageProcessingConfig
    security: SecurityConfig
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
    
    # Single Gemini config for both analysis and image generation
    # Note: Gemini 1.5 models are deprecated, using 2.0/2.5 models
    # Image generation uses gemini-2.5-flash-image (codename: Nano Banana)
    gemini_config = GeminiConfig(
        secret_name=_get_env("GEMINI_API_SECRET_NAME", "gemini-api-key"),
        analysis_model=_get_env("GEMINI_ANALYSIS_MODEL", "gemini-2.0-flash"),
        image_model=_get_env("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image"),
    )
    
    image_config = ImageProcessingConfig(
        max_file_size_bytes=int(_get_env("MAX_FILE_SIZE_BYTES", str(MAX_FILE_SIZE_BYTES))),
        allowed_mime_types=ALLOWED_MIME_TYPES,
        processing_timeout_seconds=int(_get_env("PROCESSING_TIMEOUT_SECONDS", "300")),
    )
    
    # Parse allowed origins from comma-separated env var
    origins_str = _get_env("ALLOWED_ORIGINS", "*")
    allowed_origins = tuple(o.strip() for o in origins_str.split(",") if o.strip())
    
    security_config = SecurityConfig(
        require_auth=_get_env("REQUIRE_AUTH", "false").lower() == "true",
        api_key_secret_name=_get_env("API_KEY_SECRET_NAME", "anna-ai-api-key"),
        allowed_origins=allowed_origins,
        rate_limit_per_minute=int(_get_env("RATE_LIMIT_PER_MINUTE", "60")),
    )
    
    return AppConfig(
        gcp=gcp_config,
        gemini=gemini_config,
        image_processing=image_config,
        security=security_config,
        debug=_get_env("DEBUG", "false").lower() == "true",
    )
