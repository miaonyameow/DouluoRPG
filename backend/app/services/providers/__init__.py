"""Each adapter exposes build(profile, streaming=...) and events(...)."""

from . import openai_chat, google_native, anthropic

ADAPTERS = {
    "openai": openai_chat,
    "vertex": google_native,
    "gemini": google_native,
    "anthropic": anthropic,
}


def adapter(profile):
    return ADAPTERS[profile.connection.protocol]
