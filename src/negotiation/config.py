from pydantic_settings import BaseSettings


class NegotiationConfig(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}

    anthropic_api_key: str
    huggingface_api_key: str
    remote_model: str = "claude-sonnet-4-20250514"
    gatekeeper_model: str = "Qwen/Qwen2.5-7B-Instruct"
    huggingface_base_url: str = "https://router.huggingface.co/v1"
    max_rounds: int = 3
