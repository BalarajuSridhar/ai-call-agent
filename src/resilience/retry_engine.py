# src/resilience/retry_engine.py
import time
import asyncio
import random
from typing import Callable, Type, Any, Optional, Dict
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging

from src.core.exceptions import TransientServiceError

@dataclass
class RetryConfig:
    max_attempts: int = 3
    initial_delay: float = 5.0  # 5 seconds as per requirements
    max_delay: float = 60.0
    jitter: float = 0.1  # Add jitter to prevent thundering herd
    backoff_factor: float = 2.0

class RetryEngine:
    def __init__(self, config: RetryConfig, logger: logging.Logger):
        self.config = config
        self.logger = logger
    
    def execute_with_retry(
        self,
        func: Callable,
        operation_name: str,
        service_name: str,
        *args,
        **kwargs
    ) -> Any:
        """Execute function with retry logic for transient errors"""
        last_exception = None
        
        for attempt in range(self.config.max_attempts):
            try:
                if attempt > 0:
                    self.logger.info(
                        f"Retry attempt {attempt}/{self.config.max_attempts} "
                        f"for {operation_name} on {service_name}"
                    )
                
                return func(*args, **kwargs)
                
            except Exception as e:
                last_exception = e
                
                # Check if error is retryable
                if not self._should_retry(e):
                    self.logger.warning(
                        f"Non-retryable error in {operation_name}: {e}"
                    )
                    raise e
                
                # Check if we've reached max attempts
                if attempt == self.config.max_attempts - 1:
                    self.logger.error(
                        f"Max retry attempts ({self.config.max_attempts}) "
                        f"exceeded for {operation_name}"
                    )
                    break
                
                # Calculate delay with exponential backoff and jitter
                delay = self._calculate_delay(attempt)
                
                self.logger.info(
                    f"Transient error in {operation_name}: {e}. "
                    f"Retrying in {delay:.1f}s..."
                )
                
                # Wait before retry
                time.sleep(delay)
        
        # All retries failed
        raise last_exception
    
    async def execute_with_retry_async(
        self,
        func: Callable,
        operation_name: str,
        service_name: str,
        *args,
        **kwargs
    ) -> Any:
        """Async version of execute_with_retry"""
        last_exception = None
        
        for attempt in range(self.config.max_attempts):
            try:
                if attempt > 0:
                    self.logger.info(
                        f"Retry attempt {attempt}/{self.config.max_attempts} "
                        f"for {operation_name} on {service_name}"
                    )
                
                return await func(*args, **kwargs)
                
            except Exception as e:
                last_exception = e
                
                if not self._should_retry(e):
                    self.logger.warning(
                        f"Non-retryable error in {operation_name}: {e}"
                    )
                    raise e
                
                if attempt == self.config.max_attempts - 1:
                    self.logger.error(
                        f"Max retry attempts ({self.config.max_attempts}) "
                        f"exceeded for {operation_name}"
                    )
                    break
                
                delay = self._calculate_delay(attempt)
                
                self.logger.info(
                    f"Transient error in {operation_name}: {e}. "
                    f"Retrying in {delay:.1f}s..."
                )
                
                await asyncio.sleep(delay)
        
        raise last_exception
    
    def _should_retry(self, error: Exception) -> bool:
        """Determine if an error should be retried"""
        # Check if it's a transient error from our hierarchy
        if isinstance(error, TransientServiceError):
            return True
        
        # Check for common transient error patterns
        error_str = str(error).lower()
        transient_patterns = [
            "timeout", "503", "502", "504", "connection",
            "temporarily", "unavailable", "busy", "rate limit",
            "too many requests", "429"
        ]
        
        return any(pattern in error_str for pattern in transient_patterns)
    
    def _calculate_delay(self, attempt: int) -> float:
        """Calculate delay with exponential backoff and jitter"""
        delay = min(
            self.config.initial_delay * (self.config.backoff_factor ** attempt),
            self.config.max_delay
        )
        
        # Add jitter to prevent thundering herd
        jitter = random.uniform(1 - self.config.jitter, 1 + self.config.jitter)
        return delay * jitter