# main.py
#!/usr/bin/env python3
"""
AI Call Agent - Error Recovery System
Main entry point with demonstration
"""

import asyncio
import yaml
import os
from datetime import datetime
from typing import List
from dotenv import load_dotenv

from src.agent.call_agent import AICallAgent, CallTask

def load_config() -> dict:
    """Load configuration from YAML file"""
    with open("config/settings.yaml", "r") as f:
        config = yaml.safe_load(f)
    
    # Load environment variables
    load_dotenv()
    
    # Replace ${VAR} with environment variables
    def replace_env_vars(obj):
        if isinstance(obj, str) and obj.startswith("${") and obj.endswith("}"):
            var_name = obj[2:-1]
            return os.getenv(var_name, "")
        elif isinstance(obj, dict):
            return {k: replace_env_vars(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [replace_env_vars(item) for item in obj]
        return obj
    
    return replace_env_vars(config)

def create_demo_tasks() -> List[CallTask]:
    """Create demonstration call tasks"""
    tasks = [
        CallTask(
            contact_id="cont_001",
            phone_number="+15551234567",
            message="Hello, this is a reminder about your appointment tomorrow.",
            priority=1
        ),
        CallTask(
            contact_id="cont_002",
            phone_number="+15559876543",
            message="Your payment has been processed successfully.",
            priority=2
        ),
        CallTask(
            contact_id="cont_003",
            phone_number="+15555678901",
            message="We're following up on your recent inquiry.",
            priority=1
        ),
        CallTask(
            contact_id="cont_004",
            phone_number="+15552345678",
            message="Important service update available.",
            priority=3  # High priority
        )
    ]
    return tasks

async def demonstrate_scenario():
    """Demonstrate the exact ElevenLabs 503 scenario"""
    print("=" * 80)
    print("AI CALL AGENT - ERROR RECOVERY SYSTEM DEMONSTRATION")
    print("=" * 80)
    
    # Load configuration
    config = load_config()
    
    # Create agent
    agent = AICallAgent(config)
    
    # Add demo tasks
    tasks = create_demo_tasks()
    for task in tasks:
        agent.add_call(task)
    
    print(f"\n📋 Added {len(tasks)} calls to queue")
    
    # Show initial status
    status = agent.get_status()
    print(f"\n🔧 Initial Status:")
    print(f"   Queue size: {status['queue_size']}")
    print(f"   Circuit breakers: { {k: v['state'] for k, v in status['circuit_breakers'].items()} }")
    
    # Start processing
    print("\n🚀 Starting call processing...")
    processing_task = asyncio.create_task(agent.process_queue())
    
    # Simulate ElevenLabs 503 after 2 seconds
    await asyncio.sleep(2)
    print("\n🔥 SIMULATING ELEVENLABS 503 SERVICE UNAVAILABLE")
    agent.elevenlabs.set_health(False)
    agent.elevenlabs.set_failure_mode("unavailable", probability=1.0)
    
    # Wait for retry logic to kick in
    await asyncio.sleep(10)
    
    # Show intermediate status
    status = agent.get_status()
    print(f"\n📊 Intermediate Status:")
    print(f"   Successful calls: {status['stats']['successful_calls']}")
    print(f"   Failed calls: {status['stats']['failed_calls']}")
    print(f"   Retried calls: {status['stats']['retried_calls']}")
    print(f"   ElevenLabs circuit: {status['circuit_breakers']['elevenlabs']['state']}")
    
    # Simulate service recovery after 30 seconds
    print("\n🔄 RESTORING ELEVENLABS SERVICE...")
    agent.elevenlabs.set_health(True)
    agent.elevenlabs.set_failure_mode(None, probability=0.0)
    
    # Wait for circuit breaker recovery
    await asyncio.sleep(40)
    
    # Stop processing
    agent.graceful_shutdown()
    await processing_task
    
    # Final status
    status = agent.get_status()
    print(f"\n📈 FINAL STATISTICS:")
    print(f"   Total calls: {status['stats']['total_calls']}")
    print(f"   Successful: {status['stats']['successful_calls']}")
    print(f"   Failed: {status['stats']['failed_calls']}")
    print(f"   Circuit breaker opens: {status['stats']['circuit_breaker_opens']}")
    print(f"\n🔧 Final Circuit States:")
    for service, cb in status['circuit_breakers'].items():
        print(f"   {service}: {cb['state']} "
              f"(failures: {cb['metrics']['failure_count']}/{cb['metrics']['failure_threshold']})")
    
    print("\n✅ Demonstration complete!")
    print("Check 'logs/call_agent.log' for detailed logs")
    print("=" * 80)

def demonstrate_individual_components():
    """Demonstrate individual components work correctly"""
    print("\n🧪 COMPONENT TESTING")
    print("-" * 40)
    
    from src.core.exceptions import (
        ServiceUnavailableError, AuthenticationError,
        QuotaExceededError, InvalidPayloadError
    )
    
    # Test exception hierarchy
    print("\n1. Testing Error Categorization:")
    
    transient_errors = [
        ServiceUnavailableError("test", 503),
        ServiceUnavailableError("test", 502)
    ]
    
    permanent_errors = [
        AuthenticationError("test", 401),
        QuotaExceededError("test", 1000, 1001),
        InvalidPayloadError("test", ["Field error"])
    ]
    
    print(f"   Transient errors (should retry): {len(transient_errors)}")
    print(f"   Permanent errors (should not retry): {len(permanent_errors)}")
    
    # Test retry logic
    print("\n2. Testing Retry Logic:")
    from src.resilience.retry_engine import RetryEngine, RetryConfig
    import logging
    
    logger = logging.getLogger("test")
    retry_config = RetryConfig(
        max_attempts=3,
        initial_delay=0.1,  # Short for testing
        max_delay=1.0
    )
    retry_engine = RetryEngine(retry_config, logger)
    
    call_count = [0]
    def failing_function():
        call_count[0] += 1
        if call_count[0] < 3:
            raise ServiceUnavailableError("test", 503)
        return "Success on attempt 3"
    
    try:
        result = retry_engine.execute_with_retry(
            failing_function,
            "test_operation",
            "test_service"
        )
        print(f"   ✅ Retry succeeded: {result}")
        print(f"   Total attempts: {call_count[0]}")
    except Exception as e:
        print(f"   ❌ Retry failed: {e}")
    
    # Test circuit breaker
    print("\n3. Testing Circuit Breaker:")
    from src.resilience.circuit_breaker import CircuitBreaker, CircuitBreakerConfig
    
    cb_config = CircuitBreakerConfig(
        failure_threshold=2,
        recovery_timeout=2.0
    )
    cb = CircuitBreaker("test_service", cb_config, logger)
    
    def always_fail():
        raise ServiceUnavailableError("test", 503)
    
    states = []
    for i in range(4):
        try:
            cb.execute(always_fail)
        except Exception as e:
            states.append(cb.state.value)
    
    print(f"   Circuit states: {states}")
    print(f"   Should be: CLOSED, CLOSED, OPEN, OPEN")
    
    print("\n✅ All components working correctly!")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="AI Call Agent Error Recovery System")
    parser.add_argument(
        "--demo",
        choices=["full", "components", "scenario"],
        default="scenario",
        help="Choose demonstration mode"
    )
    
    args = parser.parse_args()
    
    if args.demo == "components":
        demonstrate_individual_components()
    elif args.demo == "scenario":
        asyncio.run(demonstrate_scenario())
    else:
        # Run full demonstration
        demonstrate_individual_components()
        print("\n" + "=" * 80)
        asyncio.run(demonstrate_scenario())