"""Stage rail renderer for the Stage Shell."""

from __future__ import annotations

from reverse_api.pipeline import StageStatus
from reverse_api.theme import COLOR_INK, COLOR_INK_SOFT, COLOR_MINT, COLOR_PRIMARY, THEME_DIM
from reverse_api.vision.engine import StageViewModel

GLYPH_PENDING = "○"
GLYPH_ACTIVE = "◐"
GLYPH_DONE = "●"
GLYPH_FAILED = "✕"
GLYPH_SKIPPED = "◌"

_CONNECTOR = "──"
_NARROW_SEP = " > "


def glyph_for(status: StageStatus) -> str:
    return {
        StageStatus.PENDING: GLYPH_PENDING,
        StageStatus.ACTIVE: GLYPH_ACTIVE,
        StageStatus.DONE: GLYPH_DONE,
        StageStatus.FAILED: GLYPH_FAILED,
        StageStatus.SKIPPED: GLYPH_SKIPPED,
    }[status]


def _color_for(status: StageStatus, accent: str) -> str:
    if status == StageStatus.DONE:
        return COLOR_MINT
    if status == StageStatus.ACTIVE:
        return accent or COLOR_PRIMARY
    if status == StageStatus.FAILED:
        return COLOR_PRIMARY
    if status == StageStatus.SKIPPED:
        return THEME_DIM
    return THEME_DIM


def render_rail_plain(vm: StageViewModel, width: int = 80) -> str:
    """Plain-text rail; narrow terminals get a compact Init > Capture chain."""
    cells = vm.rail
    if width < 48:
        # Compact chain: done/failed as glyphs, active with label, pending as ○.
        labels: list[str] = []
        for cell in cells:
            g = glyph_for(cell.status)
            if cell.status == StageStatus.ACTIVE:
                labels.append(f"{g} {cell.label}" if width >= 28 else f"{g}{cell.label}")
            else:
                labels.append(g)
        return _NARROW_SEP.join(labels)

    parts: list[str] = []
    for i, cell in enumerate(cells):
        parts.append(f"{glyph_for(cell.status)} {cell.label}")
        if i < len(cells) - 1:
            parts.append(_CONNECTOR)
    return " ".join(parts)


def render_rail_rows(vm: StageViewModel, accent: str = COLOR_PRIMARY, width: int = 80) -> list[tuple[str, str]]:
    """prompt_toolkit-style (style, text) fragments for the stage rail."""
    if width < 48:
        plain = render_rail_plain(vm, width=width)
        return [(f"fg:{COLOR_INK_SOFT}", f" {plain}")]

    out: list[tuple[str, str]] = [("fg:" + THEME_DIM, " ")]
    for i, cell in enumerate(vm.rail):
        color = _color_for(cell.status, accent)
        bold = " bold" if cell.status == StageStatus.ACTIVE else ""
        out.append((f"fg:{color}{bold}", f"{glyph_for(cell.status)} {cell.label}"))
        if i < len(vm.rail) - 1:
            out.append((f"fg:{THEME_DIM}", f" {_CONNECTOR} "))
    # Trailing space keeps the rail from colliding with the next row.
    out.append(("", " "))
    _ = COLOR_INK  # token reserved for future ink-on-cream rail variants
    return out
