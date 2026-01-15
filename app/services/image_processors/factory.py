"""
Factory for creating image processor instances.

Provides a vendor-agnostic way to instantiate processors.
"""

from app.services.image_processors.base import ImageProcessor
from app.services.image_processors.nanobanana import NanoBananaProcessor
from app.utils import get_logger

logger = get_logger(__name__)


class ImageProcessorFactory:
    """
    Factory for creating image processor instances.
    
    Currently configured for NanoBanana as the default processor.
    """
    
    PROCESSORS = {
        "nanobanana": NanoBananaProcessor,
    }
    
    @classmethod
    def create(cls, provider: str = "nanobanana") -> ImageProcessor:
        """
        Create an image processor instance.
        
        Args:
            provider: Provider name. Defaults to nanobanana.
        
        Returns:
            ImageProcessor instance.
        
        Raises:
            ValueError: If provider is not supported.
        """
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
