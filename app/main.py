"""
FastAPI application entry point.

Configures and runs the image processing API.
"""

import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import process_image_router
from app.config import get_config
from app.utils import setup_logging, get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """
    Application lifespan handler.
    
    Runs setup on startup and cleanup on shutdown.
    """
    # Startup
    try:
        config = get_config()
        setup_logging(debug=config.debug)
        logger.info(
            "Application starting",
            project_id=config.gcp.project_id,
            bucket=config.gcp.bucket_name,
            processor=config.image_processing.provider,
        )
    except Exception as e:
        logger.error("Failed to load configuration", error=str(e))
        raise
    
    yield
    
    # Shutdown
    logger.info("Application shutting down")


def create_app() -> FastAPI:
    """
    Create and configure the FastAPI application.
    
    Returns:
        Configured FastAPI instance.
    """
    app = FastAPI(
        title="Product Image Processor API",
        description=(
            "AI-powered image processing service that transforms product photos "
            "into professional e-commerce images. Upload a product image and receive "
            "a marketable photo with clean background and studio lighting."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    
    # Register routers
    app.include_router(process_image_router, tags=["Image Processing"])
    
    # Add health check endpoint
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        """Check if the service is healthy."""
        return {"status": "healthy"}
    
    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        """Handle uncaught exceptions."""
        logger.error("Unhandled exception", error=str(exc), path=request.url.path)
        return JSONResponse(
            status_code=500,
            content={"error": "Internal server error"},
        )
    
    return app


# Create application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn
    
    port = int(os.getenv("PORT", "8080"))
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        reload=os.getenv("DEBUG", "false").lower() == "true",
    )

