"""Thin wrapper around Ollama's local REST API (https://github.com/ollama/ollama/blob/main/docs/api.md)."""
import json
import threading
from typing import Iterator

import requests

from config import Config


class OllamaError(Exception):
    """Raised for any problem talking to the model server (shown to the user in the GUI)."""


class OllamaClient:
    def __init__(self, config: Config):
        self.config = config

    # ---- health checks -------------------------------------------------
    def list_models(self) -> list[str]:
        try:
            r = requests.get(f"{self.config.ollama_host}/api/tags", timeout=5)
            r.raise_for_status()
        except requests.RequestException as e:
            raise OllamaError(
                "Can't reach Ollama. Is it installed and running? (Start the Ollama app, "
                "or run `ollama serve` in a terminal.)"
            ) from e
        return [m["name"] for m in r.json().get("models", [])]

    def is_available(self) -> bool:
        try:
            self.list_models()
            return True
        except OllamaError:
            return False

    def has_model(self) -> bool:
        wanted = self.config.model_name
        installed = self.list_models()
        return wanted in installed or f"{wanted}:latest" in installed

    # ---- chat ----------------------------------------------------------
    def _payload(self, messages: list[dict]) -> dict:
        payload = {
            "model": self.config.model_name,
            "messages": messages,
            "stream": True,
            "options": {
                "temperature": self.config.temperature,
                "top_p": self.config.top_p,
                "repeat_penalty": self.config.repeat_penalty,
                "num_ctx": self.config.num_ctx,
                "num_predict": self.config.max_reply_tokens,
            },
        }
        if self.config.think is not None:
            payload["think"] = self.config.think
        return payload

    def stream_chat(self, messages: list[dict], cancel: threading.Event | None = None) -> Iterator[str]:
        """Yield the reply a few tokens at a time.

        Safe to call from a worker thread (it never touches the database).
        Set `cancel` from another thread to stop generation early.
        """
        try:
            with requests.post(
                f"{self.config.ollama_host}/api/chat",
                json=self._payload(messages),
                stream=True,
                timeout=self.config.request_timeout,
            ) as resp:
                if resp.status_code == 404:
                    raise OllamaError(
                        f"Model '{self.config.model_name}' isn't installed. "
                        f"Run: ollama pull {self.config.model_name}"
                    )
                resp.raise_for_status()

                for line in resp.iter_lines():
                    if cancel is not None and cancel.is_set():
                        return
                    if not line:
                        continue
                    chunk = json.loads(line)
                    if "error" in chunk:
                        raise OllamaError(chunk["error"])
                    piece = chunk.get("message", {}).get("content", "")
                    if piece:
                        yield piece
                    if chunk.get("done"):
                        return
        except requests.RequestException as e:
            raise OllamaError(f"Request to Ollama failed: {e}") from e
