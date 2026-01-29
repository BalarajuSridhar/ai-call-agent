# config/loader.py
import os
from typing import Optional

def get_api_key(service_name: str, required: bool = False) -> Optional[str]:
    """
    Get API key from environment or use mock value.
    In production, this would validate real keys.
    """
    env_var = f"{service_name.upper()}_API_KEY"
    key = os.getenv(env_var)
    
    if not key and required:
        raise ValueError(f"Missing required API key: {env_var}")
    
    # Return mock key if not found (for demonstration)
    return key or f"mock_{service_name}_key_{os.urandom(4).hex()}"