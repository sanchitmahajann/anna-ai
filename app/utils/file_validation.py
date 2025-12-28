"""
File validation utilities for image upload handling.

Validates MIME types, file sizes, and image integrity.
"""

import io
from dataclasses import dataclass
from typing import Optional
from PIL import Image

from app.config import get_config


@dataclass
class ValidationResult:
    """Result of file validation."""
    
    is_valid: bool
    error_message: Optional[str] = None
    detected_mime_type: Optional[str] = None
    file_size_bytes: int = 0


class ImageValidator:
    """
    Validates uploaded image files.
    
    Checks MIME type, file size, and image readability.
    """
    
    # Magic bytes for image format detection
    MAGIC_BYTES = {
        b"\xff\xd8\xff": "image/jpeg",
        b"\x89PNG\r\n\x1a\n": "image/png",
        b"RIFF": "image/webp",  # WebP starts with RIFF
    }
    
    def __init__(self):
        config = get_config()
        self._max_size = config.image_processing.max_file_size_bytes
        self._allowed_types = config.image_processing.allowed_mime_types
    
    def validate(self, file_content: bytes, declared_mime_type: str) -> ValidationResult:
        """
        Validate image file content.
        
        Args:
            file_content: Raw bytes of the uploaded file.
            declared_mime_type: MIME type declared in the upload.
        
        Returns:
            ValidationResult with validation status and details.
        """
        file_size = len(file_content)
        
        # Check file size
        if file_size == 0:
            return ValidationResult(
                is_valid=False,
                error_message="Empty file uploaded",
                file_size_bytes=0,
            )
        
        if file_size > self._max_size:
            max_mb = self._max_size / (1024 * 1024)
            return ValidationResult(
                is_valid=False,
                error_message=f"File size exceeds maximum of {max_mb:.1f} MB",
                file_size_bytes=file_size,
            )
        
        # Detect actual MIME type from magic bytes
        detected_type = self._detect_mime_type(file_content)
        
        if detected_type is None:
            return ValidationResult(
                is_valid=False,
                error_message="Unable to detect image format",
                file_size_bytes=file_size,
            )
        
        # Check if type is allowed
        if detected_type not in self._allowed_types:
            allowed = ", ".join(self._allowed_types)
            return ValidationResult(
                is_valid=False,
                error_message=f"Image type '{detected_type}' not allowed. Allowed: {allowed}",
                detected_mime_type=detected_type,
                file_size_bytes=file_size,
            )
        
        # Verify image is readable/not corrupt
        if not self._is_image_readable(file_content):
            return ValidationResult(
                is_valid=False,
                error_message="Image file is corrupt or unreadable",
                detected_mime_type=detected_type,
                file_size_bytes=file_size,
            )
        
        return ValidationResult(
            is_valid=True,
            detected_mime_type=detected_type,
            file_size_bytes=file_size,
        )
    
    def _detect_mime_type(self, content: bytes) -> Optional[str]:
        """Detect MIME type from file magic bytes."""
        for magic, mime_type in self.MAGIC_BYTES.items():
            if content.startswith(magic):
                return mime_type
        
        # Special handling for WebP (check for WEBP after RIFF)
        if content[:4] == b"RIFF" and len(content) > 12:
            if content[8:12] == b"WEBP":
                return "image/webp"
        
        return None
    
    def _is_image_readable(self, content: bytes) -> bool:
        """Check if image can be opened and read by PIL."""
        try:
            with Image.open(io.BytesIO(content)) as img:
                img.verify()
            return True
        except Exception:
            return False


def get_file_extension(mime_type: str) -> str:
    """Get file extension for a MIME type."""
    extensions = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }
    return extensions.get(mime_type, ".bin")

