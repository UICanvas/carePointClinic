from __future__ import annotations

import re

EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
DATE = re.compile(r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{2,4})\b")


def redact(text: str, names: list[str], identifiers: list[str]) -> str:
    """Removes direct identifiers before text leaves the service (for example to an external LLM).
    Pattern-based redaction is a safeguard, not a guarantee: pair it with a data-processing agreement
    and a model endpoint that does not retain or train on prompts."""
    for ident in identifiers:
        if ident:
            text = re.sub(re.escape(ident), "[ID]", text, flags=re.I)
    for name in sorted({p for n in names for p in n.split() if len(p) >= 3}, key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(name)}\b", "[PATIENT]", text, flags=re.I)
    for pattern, tag in ((EMAIL, "[EMAIL]"), (SSN, "[ID]"), (DATE, "[DATE]"), (PHONE, "[PHONE]")):
        text = pattern.sub(tag, text)
    return text
