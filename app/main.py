"""
FastAPI application entry point.

Configures and runs the image processing API with web interface.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

from app.api import process_image_router
from app.config import get_config
from app.utils import setup_logging, get_logger

logger = get_logger(__name__)

# Path to static files
STATIC_DIR = Path(__file__).parent / "static"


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
        title="Anna AI - Product Image Processor",
        description=(
            "AI-powered image processing service that transforms product photos "
            "into professional e-commerce images using Gemini Vision analysis "
            "and NanoBanana image generation."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )
    
    # Mount static files
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    
    # Register API routers
    app.include_router(process_image_router, tags=["Image Processing"])
    
    # Root route - serve web interface
    @app.get("/", include_in_schema=False)
    async def root() -> FileResponse:
        """Serve the web interface."""
        return FileResponse(STATIC_DIR / "index.html")
    
    # Health check endpoint
    @app.get("/health", tags=["Health"])
    async def health_check() -> dict:
        """Check if the service is healthy."""
        return {"status": "healthy", "version": "2.0.0"}
    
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
