# src/resilience/circuit_breaker.py
import time
from enum import Enum
from typing import Callable, Any, Optional, Dict
from dataclasses import dataclass, field
from threading import Lock, RLock
import logging
from datetime import datetime, timedelta

class CircuitState(Enum):
    CLOSED = "CLOSED"      # Normal operation
    OPEN = "OPEN"          # Fail-fast, no requests allowed
    HALF_OPEN = "HALF_OPEN" # Testing if service recovered

@dataclass
class CircuitBreakerConfig:
    failure_threshold: int = 5           # Failures before opening
    recovery_timeout: float = 60.0       # Time in OPEN state before HALF_OPEN
    half_open_max_requests: int = 3      # Max requests in HALF_OPEN
    rolling_window_seconds: float = 60.0 # Time window for failures

@dataclass
class CircuitBreakerMetrics:
    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    state_changes: list = field(default_factory=list)
    last_state_change: Optional[datetime] = None

class CircuitBreaker:
    def __init__(
        self,
        name: str,
        config: CircuitBreakerConfig,
        logger: logging.Logger
    ):
        self.name = name
        self.config = config
        self.logger = logger
        self.state = CircuitState.CLOSED
        self.metrics = CircuitBreakerMetrics()
        
        # Thread safety
        self._lock = RLock()
        self._failure_timestamps = []
        self._half_open_success_count = 0
        
        # For half-open state tracking
        self._last_opened_at = None
    
    def execute(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function with circuit breaker protection"""
        with self._lock:
            # Check circuit state
            if self.state == CircuitState.OPEN:
                # Check if recovery timeout has passed
                if self._can_enter_half_open():
                    self._transition_to(CircuitState.HALF_OPEN)
                else:
                    self.metrics.total_requests += 1
                    raise Exception(
                        f"Circuit breaker OPEN for {self.name}. "
                        f"Fail-fast enabled."
                    )
            
            # Execute the function
            try:
                result = func(*args, **kwargs)
                
                # Record success
                self._record_success()
                
                # If in HALF_OPEN, check if we should close
                if self.state == CircuitState.HALF_OPEN:
                    self._half_open_success_count += 1
                    if self._half_open_success_count >= self.config.half_open_max_requests:
                        self._transition_to(CircuitState.CLOSED)
                
                return result
                
            except Exception as e:
                # Record failure
                self._record_failure()
                
                # Check if we should open the circuit
                if self._should_open_circuit():
                    self._transition_to(CircuitState.OPEN)
                
                raise e
    
    def _record_success(self):
        """Record a successful request"""
        self.metrics.total_requests += 1
        self.metrics.successful_requests += 1
        
        # Clear old failures on success streak
        if len(self._failure_timestamps) > 0:
            self._failure_timestamps.clear()
    
    def _record_failure(self):
        """Record a failed request"""
        self.metrics.total_requests += 1
        self.metrics.failed_requests += 1
        
        # Add timestamp for rolling window
        now = time.time()
        self._failure_timestamps.append(now)
        
        # Clean old failures outside window
        cutoff = now - self.config.rolling_window_seconds
        self._failure_timestamps = [
            ts for ts in self._failure_timestamps if ts > cutoff
        ]
    
    def _should_open_circuit(self) -> bool:
        """Determine if circuit should open based on failure threshold"""
        if len(self._failure_timestamps) >= self.config.failure_threshold:
            self.logger.warning(
                f"Failure threshold ({self.config.failure_threshold}) "
                f"reached for {self.name}"
            )
            return True
        return False
    
    def _can_enter_half_open(self) -> bool:
        """Check if circuit can transition from OPEN to HALF_OPEN"""
        if not self._last_opened_at:
            return False
        
        time_in_open = time.time() - self._last_opened_at
        return time_in_open >= self.config.recovery_timeout
    
    def _transition_to(self, new_state: CircuitState):
        """Transition to a new state with logging"""
        old_state = self.state
        self.state = new_state
        
        if new_state == CircuitState.OPEN:
            self._last_opened_at = time.time()
            self._half_open_success_count = 0
        elif new_state == CircuitState.CLOSED:
            self._failure_timestamps.clear()
            self._half_open_success_count = 0
        
        # Log state change
        self.metrics.state_changes.append({
            "timestamp": datetime.now().isoformat(),
            "from": old_state.value,
            "to": new_state.value,
            "name": self.name
        })
        self.metrics.last_state_change = datetime.now()
        
        self.logger.info(
            f"Circuit breaker {self.name} changed: "
            f"{old_state.value} → {new_state.value}"
        )
    
    def get_state(self) -> Dict[str, Any]:
        """Get current state and metrics"""
        with self._lock:
            return {
                "name": self.name,
                "state": self.state.value,
                "metrics": {
                    "total_requests": self.metrics.total_requests,
                    "successful_requests": self.metrics.successful_requests,
                    "failed_requests": self.metrics.failed_requests,
                    "failure_count": len(self._failure_timestamps),
                    "failure_threshold": self.config.failure_threshold
                },
                "last_state_change": (
                    self.metrics.last_state_change.isoformat()
                    if self.metrics.last_state_change else None
                )
            }