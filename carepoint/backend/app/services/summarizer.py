from __future__ import annotations

import os
import re
from typing import Protocol

KEYWORDS = ("complain", "pain", "diagnos", "assess", "plan", "prescrib", "bp", "mg", "follow", "review", "advice", "symptom")


class Summarizer(Protocol):
    name: str

    def summarize(self, redacted_text: str) -> str: ...


class RuleSummarizer:
    """Deterministic offline default: keeps the most clinically relevant sentences."""
    name = "rule-based"

    def summarize(self, redacted_text: str) -> str:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", redacted_text) if s.strip()]
        chosen = [s for s in sentences if any(k in s.lower() for k in KEYWORDS)][:3] or sentences[:2]
        return " ".join(chosen)


class AzureOpenAISummarizer:
    """Azure OpenAI chat deployment. Receives only redacted text. Pass `client` in tests; otherwise it builds
    an AzureOpenAI client (Entra ID via DefaultAzureCredential, or AZURE_OPENAI_API_KEY)."""
    name = "azure-openai"
    PROMPT = ("Summarize this clinical note in at most three sentences. Use only facts stated in the note. "
              "Do not add diagnoses, treatments or advice.")

    def __init__(self, client=None, deployment: str | None = None):
        self.deployment = deployment or os.environ.get("AZURE_OPENAI_CHAT_DEPLOYMENT", "")
        self.client = client or self._build()

    @staticmethod
    def _build():
        from openai import AzureOpenAI  # optional dependency

        kwargs = {"azure_endpoint": os.environ["AZURE_OPENAI_ENDPOINT"],
                  "api_version": os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")}
        if os.getenv("AZURE_OPENAI_API_KEY"):
            kwargs["api_key"] = os.environ["AZURE_OPENAI_API_KEY"]
        else:
            from azure.identity import DefaultAzureCredential, get_bearer_token_provider

            kwargs["azure_ad_token_provider"] = get_bearer_token_provider(
                DefaultAzureCredential(), "https://cognitiveservices.azure.com/.default")
        return AzureOpenAI(**kwargs)

    def summarize(self, redacted_text: str) -> str:
        r = self.client.chat.completions.create(
            model=self.deployment, temperature=0,
            messages=[{"role": "system", "content": self.PROMPT}, {"role": "user", "content": redacted_text}])
        return (r.choices[0].message.content or "").strip()
