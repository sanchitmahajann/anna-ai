"""
Structured logging module for Cloud Logging compatibility.

Provides JSON-formatted logs with request context for observability.
"""

import logging
import json
import sys
from datetime import datetime
from typing import Any, Optional
from contextvars import ContextVar

# Context variable for request-scoped data
request_context: ContextVar[dict[str, Any]] = ContextVar("request_context", default={})


class CloudLoggingFormatter(logging.Formatter):
    """
    Formatter that outputs JSON compatible with Google Cloud Logging.
    
    Includes severity, timestamp, and structured payload.
    """
    
    SEVERITY_MAP = {
        logging.DEBUG: "DEBUG",
        logging.INFO: "INFO",
        logging.WARNING: "WARNING",
        logging.ERROR: "ERROR",
        logging.CRITICAL: "CRITICAL",
    }
    
    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON for Cloud Logging."""
        context = request_context.get()
        
        log_entry = {
            "severity": self.SEVERITY_MAP.get(record.levelno, "DEFAULT"),
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "message": record.getMessage(),
            "logger": record.name,
        }
        
        # Add request context if available
        if context:
            log_entry.update(context)
        
        # Add exception info if present
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
        
        # Add extra fields from record
        if hasattr(record, "extra_fields"):
            log_entry.update(record.extra_fields)
        
        return json.dumps(log_entry)


class StructuredLogger:
    """
    Wrapper around Python logger for structured logging.
    
    Provides methods to log with additional context fields.
    """
    
    def __init__(self, name: str):
        self._logger = logging.getLogger(name)
    
    def _log(
        self,
        level: int,
        message: str,
        extra_fields: Optional[dict[str, Any]] = None
    ) -> None:
        """Internal log method with extra fields support."""
        record = self._logger.makeRecord(
            self._logger.name,
            level,
            "(unknown)",
            0,
            message,
            (),
            None,
        )
        if extra_fields:
            record.extra_fields = extra_fields
        self._logger.handle(record)
    
    def info(self, message: str, **kwargs: Any) -> None:
        """Log info level message with optional extra fields."""
        self._log(logging.INFO, message, kwargs if kwargs else None)
    
    def warning(self, message: str, **kwargs: Any) -> None:
        """Log warning level message with optional extra fields."""
        self._log(logging.WARNING, message, kwargs if kwargs else None)
    
    def error(self, message: str, **kwargs: Any) -> None:
        """Log error level message with optional extra fields."""
        self._log(logging.ERROR, message, kwargs if kwargs else None)
    
    def debug(self, message: str, **kwargs: Any) -> None:
        """Log debug level message with optional extra fields."""
        self._log(logging.DEBUG, message, kwargs if kwargs else None)


def setup_logging(debug: bool = False) -> None:
    """
    Configure root logger for Cloud Logging compatibility.
    
    Args:
        debug: Enable debug level logging if True.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.DEBUG if debug else logging.INFO)
    
    # Remove existing handlers
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Add structured JSON handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(CloudLoggingFormatter())
    root_logger.addHandler(handler)


def get_logger(name: str) -> StructuredLogger:
    """Get a structured logger instance."""
    return StructuredLogger(name)


def set_request_context(request_id: str, **kwargs: Any) -> None:
    """Set request-scoped context for logging."""
    context = {"request_id": request_id, **kwargs}
    request_context.set(context)


def clear_request_context() -> None:
    """Clear request-scoped context."""
    request_context.set({})

