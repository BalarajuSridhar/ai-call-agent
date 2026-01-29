# config/demo_config.py
"""
Configuration for demonstration - NO REAL API KEYS NEEDED
"""
DEMO_CONFIG = {
    "retry": {
        "max_attempts": 3,
        "initial_delay": 5.0,
        "max_delay": 60.0
    },
    "circuit_breaker": {
        "failure_threshold": 5,
        "recovery_timeout": 60.0
    },
    "services": {
        "elevenlabs": {
            "enabled": True,
            "simulation_mode": True,  # ← Key setting
            "mock_config": {
                "voices": ["Adam", "Bella", "Charlie"],
                "default_language": "en",
                "stability": 0.75
            }
        },
        "llm": {
            "enabled": True,
            "simulation_mode": True,  # ← Key setting
            "mock_config": {
                "model": "gpt-4-simulated",
                "max_tokens": 1000,
                "temperature": 0.7
            }
        }
    },
    "alerts": {
        "enabled": True,
        "simulation_mode": True,  # ← Key setting
        "mock_channels": {
            "telegram": {
                "simulated": True,
                "log_to_file": True  # Log alerts instead of sending
            },
            "email": {
                "simulated": True,
                "log_to_console": True
            },
            "webhook": {
                "simulated": True,
                "log_to_file": True
            }
        }
    }
}