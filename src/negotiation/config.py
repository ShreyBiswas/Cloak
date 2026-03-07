from pydantic_settings import BaseSettings


class NegotiationConfig(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    anthropic_api_key: str
    fireworks_api_key: str
    remote_model: str = "claude-sonnet-4-6-20250514"
    gatekeeper_model: str = "accounts/fireworks/models/kimi-k2-instruct"
    fireworks_base_url: str = "https://api.fireworks.ai/inference/v1"
    max_rounds: int = 3
