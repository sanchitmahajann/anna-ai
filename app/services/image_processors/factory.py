"""
Factory for creating image processor instances.

Provides a vendor-agnostic way to instantiate processors.
"""

from typing import Optional

from app.services.image_processors.base import ImageProcessor
from app.services.image_processors.replicate import ReplicateProcessor
from app.config import get_config
from app.utils import get_logger

logger = get_logger(__name__)


class ImageProcessorFactory:
    """
    Factory for creating image processor instances.
    
    Supports multiple providers with configuration-based selection.
    """
    
    # Registry of available processors
    PROCESSORS = {
        "replicate": ReplicateProcessor,
    }
    
    @classmethod
    def create(cls, provider: Optional[str] = None) -> ImageProcessor:
        """
        Create an image processor instance.
        
        Args:
            provider: Provider name. If None, uses config default.
        
        Returns:
            ImageProcessor instance.
        
        Raises:
            ValueError: If provider is not supported.
        """
        if provider is None:
            config = get_config()
            provider = config.image_processing.provider
        
        provider = provider.lower()
        
        if provider not in cls.PROCESSORS:
            available = ", ".join(cls.PROCESSORS.keys())
            raise ValueError(
                f"Unknown image processor provider: '{provider}'. "
                f"Available providers: {available}"
            )
        
        processor_class = cls.PROCESSORS[provider]
        processor = processor_class()
        
        logger.info("Created image processor", provider=provider)
        
        return processor
    
    @classmethod
    def register_processor(cls, name: str, processor_class: type) -> None:
        """
        Register a new processor type.
        
        Args:
            name: Provider name.
            processor_class: Processor class type.
        """
        cls.PROCESSORS[name.lower()] = processor_class
        logger.info("Registered image processor", provider=name)
    
    @classmethod
    def available_providers(cls) -> list[str]:
        """Get list of available provider names."""
        return list(cls.PROCESSORS.keys())

