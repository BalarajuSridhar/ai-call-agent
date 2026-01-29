# src/services/base_client.py
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import random
import time
from datetime import datetime

from src.core.exceptions import (
    ServiceUnavailableError, TimeoutError,
    AuthenticationError, QuotaExceededError,
    InvalidPayloadError
)

class BaseServiceClient(ABC):
    """Base class for all service clients"""
    
    def __init__(self, service_name: str, config: Dict[str, Any]):
        self.service_name = service_name
        self.config = config
        self._is_healthy = True
        self._failure_mode = None  # "timeout", "unavailable", "auth", "quota"
        self._failure_probability = 0.0
        self._request_count = 0
        self._quota_limit = config.get("quota_limit", 1000)
    
    def simulate_request(
        self,
        operation: str,
        data: Optional[Dict] = None,
        force_error: Optional[str] = None
    ) -> Dict[str, Any]:
        """Simulate a service request with configurable failures"""
        self._request_count += 1
        
        # Check quota
        if self._request_count > self._quota_limit:
            raise QuotaExceededError(
                service=self.service_name,
                limit=self._quota_limit,
                used=self._request_count
            )
        
        # Check if service is healthy
        if not self._is_healthy and not force_error == "healthy":
            raise ServiceUnavailableError(
                service=self.service_name,
                status_code=503
            )
        
        # Apply forced error if specified
        if force_error:
            return self._apply_forced_error(force_error, operation, data)
        
        # Apply random failures based on probability
        if random.random() < self._failure_probability:
            error_type = self._failure_mode or random.choice([
                "timeout", "unavailable", "auth"
            ])
            return self._apply_forced_error(error_type, operation, data)
        
        # Simulate successful request with realistic delay
        processing_time = random.uniform(0.1, 2.0)
        time.sleep(processing_time)
        
        return {
            "success": True,
            "service": self.service_name,
            "operation": operation,
            "processing_time": processing_time,
            "timestamp": datetime.now().isoformat(),
            "request_id": f"req_{self._request_count:08d}",
            "data": self._generate_response_data(operation, data)
        }
    
    def _apply_forced_error(
        self,
        error_type: str,
        operation: str,
        data: Optional[Dict]
    ) -> Dict[str, Any]:
        """Apply specific error type"""
        if error_type == "timeout":
            time.sleep(30)  # Simulate timeout
            raise TimeoutError(service=self.service_name, timeout=30)
        
        elif error_type == "unavailable":
            raise ServiceUnavailableError(
                service=self.service_name,
                status_code=503
            )
        
        elif error_type == "auth":
            raise AuthenticationError(
                service=self.service_name,
                status_code=401
            )
        
        elif error_type == "quota":
            raise QuotaExceededError(
                service=self.service_name,
                limit=self._quota_limit,
                used=self._request_count + 100
            )
        
        elif error_type == "invalid_payload":
            raise InvalidPayloadError(
                service=self.service_name,
                validation_errors=["Field 'phone' is required"]
            )
        
        else:
            # Default to service unavailable
            raise ServiceUnavailableError(
                service=self.service_name,
                status_code=500
            )
    
    @abstractmethod
    def _generate_response_data(
        self,
        operation: str,
        input_data: Optional[Dict]
    ) -> Dict[str, Any]:
        """Generate realistic response data for the specific service"""
        pass
    
    def set_health(self, is_healthy: bool):
        """Set service health status"""
        self._is_healthy = is_healthy
    
    def set_failure_mode(
        self,
        mode: Optional[str] = None,
        probability: float = 0.0
    ):
        """Configure failure simulation"""
        self._failure_mode = mode
        self._failure_probability = probability

# src/services/elevenlabs.py
class ElevenLabsClient(BaseServiceClient):
    """Simulated ElevenLabs TTS service client"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("elevenlabs", config)
        self.voice_id = config.get("default_voice", "21m00Tcm4TlvDq8ikWAM")
        self.stability = config.get("stability", 0.75)
        self.similarity_boost = config.get("similarity_boost", 0.75)
    
    def synthesize_speech(self, text: str, voice_id: Optional[str] = None) -> Dict:
        """Simulate TTS synthesis"""
        return self.simulate_request("synthesize_speech", {"text": text, "voice": voice_id or self.voice_id})
    
    def _generate_response_data(self, operation: str, input_data: Optional[Dict]) -> Dict:
        """Generate realistic TTS response"""
        if operation == "synthesize_speech":
            text = input_data.get("text", "") if input_data else ""
            word_count = len(text.split())
            audio_duration = word_count * 0.4  # Approximate
            
            return {
                "audio_url": f"https://api.elevenlabs.io/v1/audio/{random.randint(100000, 999999)}",
                "duration_seconds": round(audio_duration, 2),
                "voice_id": input_data.get("voice", self.voice_id) if input_data else self.voice_id,
                "text_length": len(text),
                "word_count": word_count,
                "model_id": "eleven_monolingual_v1"
            }
        
        return {"operation": operation, "simulated": True}

# src/services/llm.py
class LLMClient(BaseServiceClient):
    """Simulated LLM service client (OpenAI, Anthropic, etc.)"""
    
    def __init__(self, config: Dict[str, Any]):
        super().__init__("llm", config)
        self.model = config.get("model", "gpt-4")
        self.temperature = config.get("temperature", 0.7)
        self.max_tokens = config.get("max_tokens", 1000)
    
    def generate_response(self, prompt: str, context: Optional[Dict] = None) -> Dict:
        """Simulate LLM response generation"""
        data = {"prompt": prompt, "context": context}
        return self.simulate_request("generate_response", data)
    
    def _generate_response_data(self, operation: str, input_data: Optional[Dict]) -> Dict:
        """Generate realistic LLM response"""
        if operation == "generate_response":
            prompt = input_data.get("prompt", "") if input_data else ""
            words = prompt.split()[:20]
            
            # Generate realistic-looking response
            responses = [
                f"I understand you're asking about {prompt[:30]}... Based on my analysis, I recommend...",
                f"Thank you for your inquiry. The information you're seeking suggests that...",
                f"After processing your request, I've determined that the best course of action is...",
                f"I've analyzed your query and found several relevant points. First...",
                f"Based on the context provided, my response is structured as follows..."
            ]
            
            return {
                "response": random.choice(responses),
                "model": self.model,
                "tokens_used": random.randint(50, 500),
                "finish_reason": "stop",
                "processing_time_ms": random.randint(200, 2000)
            }
        
        return {"operation": operation, "simulated": True}