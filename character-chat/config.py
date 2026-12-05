"""Central configuration. Edit values here (or later load them from the settings table)."""
from dataclasses import dataclass, field
from pathlib import Path

APP_DIR = Path.home() / ".character_chat"


@dataclass
class Config:
    # --- LLM server ---
    ollama_host: str = "http://localhost:11434"
    model_name: str = "qwen2.5:7b-instruct"   # use "qwen2.5:3b" on weaker hardware
    request_timeout: int = 120                # seconds to wait for the server

    # --- Generation options ---
    temperature: float = 0.8
    top_p: float = 0.9
    repeat_penalty: float = 1.1
    num_ctx: int = 8192                       # context window sent to the model
    max_reply_tokens: int = 512               # cap on reply length (num_predict)
    # Only matters for "thinking" models (e.g. newer Qwen3.x). Set False to hide
    # the reasoning step, which you usually don't want in roleplay. None = don't send.
    think: bool | None = None

    # --- App ---
    db_path: Path = field(default_factory=lambda: APP_DIR / "chat.db")
    user_name: str = "User"
