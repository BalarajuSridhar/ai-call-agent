# src/core/exceptions.py
from enum import Enum
from typing import Optional, Dict, Any

class ErrorCategory(Enum):
    TRANSIENT = "transient"    # Can be retried
    PERMANENT = "permanent"    # Should not be retried
    CONFIGURATION = "config"   # Configuration error
    BUSINESS = "business"      # Business logic error

class ServiceError(Exception):
    """Base exception for all service errors"""
    def __init__(
        self,
        service: str,
        message: str,
        category: ErrorCategory,
        status_code: Optional[int] = None,
        retryable: bool = True,
        details: Optional[Dict[str, Any]] = None
    ):
        self.service = service
        self.category = category
        self.status_code = status_code
        self.retryable = retryable
        self.details = details or {}
        super().__init__(f"[{service}] {message}")

class TransientServiceError(ServiceError):
    """Transient errors - network issues, timeouts, 5xx errors"""
    def __init__(self, service: str, message: str, **kwargs):
        super().__init__(
            service=service,
            message=message,
            category=ErrorCategory.TRANSIENT,
            retryable=True,
            **kwargs
        )

class PermanentServiceError(ServiceError):
    """Permanent errors - auth failures, invalid data, 4xx errors"""
    def __init__(self, service: str, message: str, **kwargs):
        super().__init__(
            service=service,
            message=message,
            category=ErrorCategory.PERMANENT,
            retryable=False,
            **kwargs
        )

# Specific error types
class TimeoutError(TransientServiceError):
    def __init__(self, service: str, timeout: float):
        super().__init__(
            service=service,
            message=f"Request timed out after {timeout}s",
            details={"timeout_seconds": timeout}
        )

class ServiceUnavailableError(TransientServiceError):
    def __init__(self, service: str, status_code: int = 503):
        super().__init__(
            service=service,
            message=f"Service unavailable (HTTP {status_code})",
            status_code=status_code,
            details={"http_status": status_code}
        )

class AuthenticationError(PermanentServiceError):
    def __init__(self, service: str, status_code: int = 401):
        super().__init__(
            service=service,
            message=f"Authentication failed (HTTP {status_code})",
            status_code=status_code
        )

class QuotaExceededError(PermanentServiceError):
    def __init__(self, service: str, limit: int, used: int):
        super().__init__(
            service=service,
            message=f"Quota exceeded: {used}/{limit}",
            details={"limit": limit, "used": used}
        )

class InvalidPayloadError(PermanentServiceError):
    def __init__(self, service: str, validation_errors: list):
        super().__init__(
            service=service,
            message="Invalid request payload",
            details={"validation_errors": validation_errors}
        )