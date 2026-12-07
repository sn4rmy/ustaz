from app.config import settings
from app.llm.base import ChatMessage, LLMError, post_json

URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
# Thinking is on by default and counts towards this limit, so it is not set low.
MAX_TOKENS = 16000


def generate(
    model: str, system: str, messages: list[ChatMessage]
) -> tuple[str, int, int]:
    if not settings.anthropic_api_key:
        raise LLMError("ANTHROPIC_API_KEY is not set")
    headers = {
        "x-api-key": settings.anthropic_api_key,
        "anthropic-version": API_VERSION,
    }
    body = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "messages": messages,
    }
    data = post_json(URL, headers, body)

    # The answer can start with thinking blocks, so text blocks are picked by type.
    texts = [
        block["text"] for block in data.get("content", []) if block["type"] == "text"
    ]
    if not texts:
        raise LLMError(
            f"Anthropic returned no text, stop_reason: {data.get('stop_reason')}"
        )
    usage = data.get("usage", {})
    # output_tokens already includes thinking tokens.
    return "".join(texts), usage.get("input_tokens", 0), usage.get("output_tokens", 0)
