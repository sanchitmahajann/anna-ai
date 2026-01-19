"""
Abstract base class for image processors.

Defines the vendor-agnostic interface for AI image processing.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ProcessingResult:
    """Result of image processing operation."""
    
    success: bool
    output_path: Optional[str] = None
    error_message: Optional[str] = None
    processing_time_ms: int = 0


class ImageProcessor(ABC):
    """
    Abstract base class for image processing implementations.
    
    All image processor implementations must inherit from this class
    and implement the process method.
    """
    
    @abstractmethod
    def process(
        self,
        inputs: dict[str, str],
        prompt: str,
        output_path: str,
    ) -> ProcessingResult:
        """
        Process images using AI image editing.
        
        Args:
            inputs: Dictionary of input names to file paths (e.g., {'sketch': 'path/to/sketch.jpg'}).
            prompt: Text prompt describing the desired transformation.
            output_path: Path where the output image should be saved.
        
        Returns:
            ProcessingResult with success status and output path or error.
        """
        pass
    
    @abstractmethod
    def health_check(self) -> bool:
        """
        Check if the processor service is available.
        
        Returns:
            True if the service is healthy, False otherwise.
        """
        pass
    
    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Return the name of the provider."""
        pass

