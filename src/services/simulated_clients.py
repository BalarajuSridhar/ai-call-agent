# src/services/simulated_clients.py
class SimulatedServiceClient:
    """Base class for simulated services that don't need real API keys"""
    
    def __init__(self, service_name: str):
        self.service_name = service_name
        self._is_healthy = True
        self._failure_scenarios = {
            "503": {"status": 503, "message": "Service Unavailable"},
            "429": {"status": 429, "message": "Rate Limit Exceeded"},
            "401": {"status": 401, "message": "Unauthorized"},
            "timeout": {"status": 0, "message": "Request Timeout"}
        }
    
    def simulate_api_call(self, operation: str, should_fail: bool = False, 
                         failure_type: str = "503") -> dict:
        """Simulate an API call without needing real keys"""
        import time
        import random
        
        if not self._is_healthy:
            should_fail = True
            failure_type = "503"
        
        if should_fail:
            # Simulate failure
            time.sleep(random.uniform(0.5, 2.0))
            
            if failure_type == "timeout":
                time.sleep(30)  # Long timeout
                raise TimeoutError(f"{self.service_name} timeout")
            
            failure = self._failure_scenarios.get(failure_type, 
                                                 self._failure_scenarios["503"])
            raise Exception(
                f"{self.service_name} {operation} failed: "
                f"{failure['message']} ({failure['status']})"
            )
        
        # Simulate successful call
        processing_time = random.uniform(0.1, 1.5)
        time.sleep(processing_time)
        
        return {
            "success": True,
            "service": self.service_name,
            "operation": operation,
            "processing_time": processing_time,
            "data": {
                "simulated": True,
                "timestamp": time.time(),
                "request_id": f"sim_{random.randint(100000, 999999)}"
            }
        }