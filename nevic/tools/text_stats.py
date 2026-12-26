"""Custom tool, and the simplest template for writing your own."""
import re

from .registry import registry


@registry.tool(
    "Count words, characters, sentences and estimated reading time of a text.",
    {"text": {"type": "string", "description": "The text to analyse"}},
    ["text"],
)
def text_stats(text: str):
    words = re.findall(r"\b[\w'’-]+\b", text)
    sentences = [s for s in re.split(r"[.!?]+", text) if s.strip()]
    return {"words": len(words), "characters": len(text), "sentences": len(sentences),
            "reading_minutes": round(len(words) / 200, 1)}
