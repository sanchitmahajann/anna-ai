"""
FastAPI application entry point.

Configures and runs the image processing API with web interface.
"""

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncGenerator, Optional

from fastapi import FastAPI, Request, Depends, HTTPException, Security
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import APIKeyHeader

from app.api import process_image_router
from app.config import get_config
from app.utils import setup_logging, get_logger

logger = get_logger(__name__)

# Path to static files
STATIC_DIR = Path(__file__).parent / "static"

# API key header for optional authentication
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


async def verify_api_key(api_key: Optional[str] = Security(api_key_header)) -> Optional[str]:
    """
    Verify API key if authentication is required.
    
    Returns the API key if valid, raises HTTPException if invalid.
    """
    config = get_config()
    
    if not config.security.require_auth:
        return None
    
    if not api_key:
        raise HTTPException(
            status_code=401,
            detail="API key required. Include X-API-Key header.",
        )
    
    # Load expected API key from Secret Manager
    try:
        from app.services import SecretManagerService
        secret_service = SecretManagerService()
        expected_key = secret_service.get_secret(config.security.api_key_secret_name)
        
        if api_key != expected_key:
            raise HTTPException(status_code=403, detail="Invalid API key")
        
        return api_key
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Failed to verify API key", error=str(e))
        raise HTTPException(status_code=500, detail="Authentication error")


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
            auth_required=config.security.require_auth,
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
    config = get_config()
    
    app = FastAPI(
        title="Anna AI - Creative Image Studio",
        description=(
            "AI-powered creative service that transforms product photos, sketches, "
            "and fabrics into professional marketing images using Gemini Vision "
            "analysis and NanoBanana image generation."
        ),
        version="2.0.0",
        lifespan=lifespan,
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(config.security.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )
    
    # Mount static files
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    
    # Register API routers with optional auth dependency
    if config.security.require_auth:
        app.include_router(
            process_image_router,
            tags=["Image Processing"],
            dependencies=[Depends(verify_api_key)],
        )
    else:
        app.include_router(process_image_router, tags=["Image Processing"])
    
    # Root route - serve web interface (no auth required)
    @app.get("/", include_in_schema=False)
    async def root() -> FileResponse:
        """Serve the web interface."""
        return FileResponse(STATIC_DIR / "index.html")
    
    # Health check endpoint (no auth required)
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
