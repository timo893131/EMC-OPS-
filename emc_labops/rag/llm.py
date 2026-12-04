"""Optional LLM for writing the answer. Without a key the answer is extractive.

The API key is read only from the environment (``ANTHROPIC_API_KEY``); nothing
is stored in config files.
"""

from __future__ import annotations

import logging
import os
from typing import Protocol

log = logging.getLogger("emc_labops")

DEFAULT_MODEL = "claude-opus-5-5"


class LLM(Protocol):
    name: str

    def generate(self, system: str, prompt: str) -> str | None:
        """Answer text, or ``None`` if the model declined or the call failed."""
        ...


class ClaudeLLM:
    def __init__(self, model: str | None = None):
        import anthropic

        self.name = model or os.environ.get("EMC_LABOPS_LLM_MODEL", DEFAULT_MODEL)
        self._anthropic = anthropic
        self._client = anthropic.Anthropic(timeout=60.0)

    def generate(self, system: str, prompt: str) -> str | None:
        a = self._anthropic
        try:
            msg = self._client.beta.messages.create(
                model=self.name,
                max_tokens=4000,
                system=system,
                messages=[{"role": "user", "content": prompt}],
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (a.APIStatusError, a.APIConnectionError) as e:
            log.warning("LLM call failed; using extractive answer", extra={"error": str(e)})
            return None
        if msg.stop_reason == "refusal":
            return None
        text = "".join(b.text for b in msg.content if b.type == "text").strip()
        return text or None


def get_llm(enabled: bool) -> LLM | None:
    """Claude when enabled in config *and* a key is in the environment, else ``None``."""
    if not enabled or not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        return ClaudeLLM()
    except ImportError:
        log.warning("llm_enabled but the 'anthropic' package is not installed (pip install .[llm])")
        return None
