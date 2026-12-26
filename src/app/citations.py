"""Helpers for exposing File Search citations from Responses API output."""

from __future__ import annotations

from typing import Any


def citation_filename(annotation: Any) -> str | None:
    """Return a useful source label for a File Search citation annotation."""
    if getattr(annotation, "type", None) != "file_citation":
        return None
    return (
        getattr(annotation, "filename", None)
        or getattr(annotation, "file_id", None)
        or "file citation"
    )


def extract_file_citations(response: Any) -> list[str]:
    """Collect distinct cited filenames from response text annotations."""
    citations: list[str] = []
    for item in getattr(response, "output", ()) or ():
        if getattr(item, "type", None) != "message":
            continue
        for content in getattr(item, "content", ()) or ():
            for annotation in getattr(content, "annotations", ()) or ():
                filename = citation_filename(annotation)
                if filename:
                    citations.append(filename)
    return list(dict.fromkeys(citations))


def format_citation_footer(citations: list[str]) -> str:
    """Format source filenames for terminal output."""
    if not citations:
        return ""
    return "Sources: " + ", ".join(citations)
