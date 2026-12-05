"""Keeps the prompt inside the model's context window by dropping the oldest middle messages."""
from data.message_repo import Message


def estimate_tokens(text: str) -> int:
    """Rough estimate (~4 characters per token). Swap for a real tokenizer later if needed."""
    return len(text) // 4 + 4


class ContextManager:
    def __init__(self, num_ctx: int, reply_reserve: int):
        self.num_ctx = num_ctx
        self.reply_reserve = reply_reserve

    def trim(self, system_prompt: str, history: list[Message]) -> list[Message]:
        """Return the messages to send.

        Rules: always keep the opening assistant message (anchors the character) and the
        newest message; fill the remaining budget with the most recent turns.
        """
        if not history:
            return []

        budget = self.num_ctx - self.reply_reserve - estimate_tokens(system_prompt)

        anchor: list[Message] = []
        rest = history
        if history[0].role == "assistant":
            anchor, rest = [history[0]], history[1:]
            budget -= estimate_tokens(anchor[0].content)

        kept: list[Message] = []
        for i, msg in enumerate(reversed(rest)):
            cost = estimate_tokens(msg.content)
            if i > 0 and cost > budget:      # i == 0: always keep the newest message
                break
            kept.append(msg)
            budget -= cost
        kept.reverse()
        return anchor + kept
