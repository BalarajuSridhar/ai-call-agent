# src/agent/call_agent.py
import asyncio
import json
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from datetime import datetime
import logging
from queue import Queue, Empty

from src.core.exceptions import (
    ServiceError, TransientServiceError, PermanentServiceError
)
from src.resilience.retry_engine import RetryEngine, RetryConfig
from src.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
from src.resilience.health_checker import HealthChecker
from src.observability.logger import StructuredLogger
from src.observability.alerts import AlertManager
from src.services.elevenlabs import ElevenLabsClient
from src.services.llm import LLMClient
from src.services.crm import CRMClient

@dataclass
class CallTask:
    """Represents a call to be made"""
    contact_id: str
    phone_number: str
    message: str
    priority: int = 1
    metadata: Dict[str, Any] = field(default_factory=dict)
    created_at: datetime = field(default_factory=datetime.now)
    retry_count: int = 0
    max_retries: int = 3

@dataclass
class CallResult:
    """Result of a call attempt"""
    task: CallTask
    success: bool
    error: Optional[str] = None
    error_type: Optional[str] = None
    service_used: Optional[str] = None
    duration: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)

class AICallAgent:
    """Main AI Call Agent with full error recovery"""
    
    def __init__(self, config: Dict[str, Any]):
        # Configuration
        self.config = config
        
        # Initialize logging
        self.logger = StructuredLogger(
            name="ai_call_agent",
            log_file=config.get("log_file", "call_agent.log"),
            google_sheets_config=config.get("google_sheets")
        )
        
        # Initialize alerting
        self.alert_manager = AlertManager(config.get("alerts", {}))
        
        # Initialize resilience components
        retry_config = RetryConfig(
            max_attempts=config.get("retry_max_attempts", 3),
            initial_delay=config.get("retry_initial_delay", 5.0),
            max_delay=config.get("retry_max_delay", 60.0)
        )
        self.retry_engine = RetryEngine(retry_config, self.logger)
        
        # Initialize circuit breakers for each service
        cb_config = CircuitBreakerConfig(
            failure_threshold=config.get("circuit_breaker_threshold", 5),
            recovery_timeout=config.get("circuit_breaker_timeout", 60.0)
        )
        
        self.circuit_breakers = {
            "elevenlabs": CircuitBreaker("elevenlabs", cb_config, self.logger),
            "llm": CircuitBreaker("llm", cb_config, self.logger),
            "crm": CircuitBreaker("crm", cb_config, self.logger)
        }
        
        # Initialize service clients
        self.elevenlabs = ElevenLabsClient(config.get("elevenlabs", {}))
        self.llm = LLMClient(config.get("llm", {}))
        self.crm = CRMClient(config.get("crm", {}))
        
        # Initialize health checker
        self.health_checker = HealthChecker(
            services={
                "elevenlabs": self.elevenlabs,
                "llm": self.llm,
                "crm": self.crm
            },
            check_interval=config.get("health_check_interval", 30),
            logger=self.logger
        )
        
        # Call queue
        self.call_queue = Queue()
        self.active = False
        
        # Statistics
        self.stats = {
            "total_calls": 0,
            "successful_calls": 0,
            "failed_calls": 0,
            "retried_calls": 0,
            "circuit_breaker_opens": 0
        }
    
    def add_call(self, task: CallTask):
        """Add a call to the processing queue"""
        self.call_queue.put(task)
        self.logger.info(
            "call_added",
            contact_id=task.contact_id,
            phone=task.phone_number,
            priority=task.priority
        )
    
    async def process_call(self, task: CallTask) -> CallResult:
        """Process a single call with full error recovery"""
        start_time = datetime.now()
        
        try:
            # Step 1: Generate response using LLM
            llm_response = await self._call_with_resilience(
                service="llm",
                operation="generate_response",
                func=lambda: self.llm.generate_response(task.message),
                task=task
            )
            
            # Step 2: Synthesize speech using ElevenLabs
            tts_response = await self._call_with_resilience(
                service="elevenlabs",
                operation="synthesize_speech",
                func=lambda: self.elevenlabs.synthesize_speech(llm_response["response"]),
                task=task
            )
            
            # Step 3: Update CRM
            crm_response = await self._call_with_resilience(
                service="crm",
                operation="update_contact",
                func=lambda: self.crm.update_contact(
                    contact_id=task.contact_id,
                    data={"last_call": datetime.now().isoformat()}
                ),
                task=task
            )
            
            # Step 4: Simulate making the actual call
            call_success = await self._simulate_phone_call(
                phone=task.phone_number,
                audio_url=tts_response["audio_url"]
            )
            
            if call_success:
                duration = (datetime.now() - start_time).total_seconds()
                result = CallResult(
                    task=task,
                    success=True,
                    service_used="all",
                    duration=duration
                )
                
                self.stats["successful_calls"] += 1
                self.logger.info(
                    "call_successful",
                    contact_id=task.contact_id,
                    duration=duration,
                    services_used=["llm", "elevenlabs", "crm"]
                )
                
                return result
            else:
                raise Exception("Phone call simulation failed")
            
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            
            # Determine error type
            error_type = "transient" if isinstance(e, TransientServiceError) else "permanent"
            
            result = CallResult(
                task=task,
                success=False,
                error=str(e),
                error_type=error_type,
                duration=duration
            )
            
            self.stats["failed_calls"] += 1
            
            # Log the failure
            self.logger.error(
                "call_failed",
                contact_id=task.contact_id,
                error=str(e),
                error_type=error_type,
                duration=duration,
                retry_count=task.retry_count
            )
            
            # Send alert for critical failures
            if error_type == "permanent" or task.retry_count >= task.max_retries:
                self.alert_manager.send_alert(
                    level="error",
                    message=f"Call failed permanently: {task.contact_id}",
                    details={
                        "error": str(e),
                        "contact": task.contact_id,
                        "phone": task.phone_number
                    }
                )
            
            return result
    
    async def _call_with_resilience(
        self,
        service: str,
        operation: str,
        func: callable,
        task: CallTask
    ) -> Any:
        """Make a service call with retry and circuit breaker protection"""
        circuit_breaker = self.circuit_breakers[service]
        
        # Check if circuit is open (fail-fast)
        cb_state = circuit_breaker.get_state()
        if cb_state["state"] == "OPEN":
            self.logger.warning(
                "circuit_breaker_open",
                service=service,
                contact_id=task.contact_id
            )
            
            # Queue this task for later retry if it's important
            if task.priority > 1:
                task.retry_count += 1
                self.call_queue.put(task)
                self.stats["retried_calls"] += 1
            
            raise Exception(f"Service {service} unavailable (circuit breaker open)")
        
        try:
            # Execute with circuit breaker protection
            result = circuit_breaker.execute(func)
            return result
            
        except Exception as e:
            # Check if this is a retryable error
            if isinstance(e, TransientServiceError) and task.retry_count < task.max_retries:
                # Use retry engine for transient errors
                try:
                    result = await self.retry_engine.execute_with_retry_async(
                        func=lambda: circuit_breaker.execute(func),
                        operation_name=operation,
                        service_name=service
                    )
                    return result
                except Exception as retry_error:
                    # All retries failed
                    self.logger.error(
                        "retries_exhausted",
                        service=service,
                        operation=operation,
                        contact_id=task.contact_id,
                        error=str(retry_error),
                        retry_count=task.retry_count
                    )
                    
                    # Check if circuit breaker opened
                    if cb_state["state"] == "OPEN":
                        self.stats["circuit_breaker_opens"] += 1
                        self.alert_manager.send_alert(
                            level="warning",
                            message=f"Circuit breaker opened for {service}",
                            details={
                                "service": service,
                                "state": "OPEN",
                                "contact_id": task.contact_id
                            }
                        )
                    
                    raise retry_error
            else:
                # Non-retryable error or max retries reached
                raise e
    
    async def _simulate_phone_call(self, phone: str, audio_url: str) -> bool:
        """Simulate making a phone call (would be real in production)"""
        # In production, this would integrate with a telephony service
        # For simulation, we'll just check if services are healthy
        
        # Check all services are healthy
        health_status = self.health_checker.get_status()
        all_healthy = all(
            status["healthy"] for status in health_status.values()
        )
        
        if not all_healthy:
            self.logger.warning(
                "degraded_call_attempt",
                phone=phone,
                unhealthy_services=[
                    name for name, status in health_status.items()
                    if not status["healthy"]
                ]
            )
            
            # In graceful degradation mode, we could:
            # 1. Use cached audio instead of TTS
            # 2. Use simpler LLM responses
            # 3. Skip CRM update
            # For now, we'll simulate partial success
            return random.random() > 0.5  # 50% success rate in degraded mode
        
        # Simulate normal call with 90% success rate
        return random.random() > 0.1
    
    async def process_queue(self):
        """Process all calls in the queue with graceful degradation"""
        self.active = True
        self.health_checker.start()  # Start background health checks
        
        self.logger.info("queue_processing_started", queue_size=self.call_queue.qsize())
        
        while self.active and not self.call_queue.empty():
            try:
                # Get next task (non-blocking)
                task = self.call_queue.get_nowait()
                
                # Process the call
                result = await self.process_call(task)
                
                # Update statistics
                self.stats["total_calls"] += 1
                
                # Log result
                self.logger.info(
                    "call_processed",
                    contact_id=task.contact_id,
                    success=result.success,
                    error=result.error,
                    duration=result.duration
                )
                
            except Empty:
                # Queue is empty
                await asyncio.sleep(1)
                continue
                
            except Exception as e:
                self.logger.error("queue_processing_error", error=str(e))
                await asyncio.sleep(5)  # Back off on critical errors
        
        self.health_checker.stop()
        self.logger.info(
            "queue_processing_completed",
            stats=self.stats,
            circuit_breaker_states={
                name: cb.get_state()["state"]
                for name, cb in self.circuit_breakers.items()
            }
        )
    
    def get_status(self) -> Dict[str, Any]:
        """Get current system status"""
        return {
            "active": self.active,
            "queue_size": self.call_queue.qsize(),
            "stats": self.stats,
            "circuit_breakers": {
                name: cb.get_state()
                for name, cb in self.circuit_breakers.items()
            },
            "health_status": self.health_checker.get_status(),
            "alerts_enabled": self.alert_manager.get_status()
        }
    
    def graceful_shutdown(self):
        """Gracefully shutdown the agent"""
        self.active = False
        self.health_checker.stop()
        self.logger.info("agent_shutdown", final_stats=self.stats)