"""Shared drawing helpers for Stage Shell heroes."""

from __future__ import annotations


def frame_lines(motif: tuple[str, ...] | list[str], title: str = "", width: int = 40) -> list[str]:
    """Left-pad motif lines; optionally prefix a title line."""
    lines: list[str] = []
    if title:
        lines.append(title[: max(1, width)])
    for row in motif:
        lines.append(row[: max(1, width)])
    return lines
