"""Per-stage hero canvases (ASCII) for the Stage Shell."""

from __future__ import annotations

from reverse_api.pipeline import Stage
from reverse_api.vision.copy import headline_for
from reverse_api.vision.engine import StageViewModel
from reverse_api.vision.scenes import frame_lines


HERO_MOTIFS: dict[Stage, tuple[str, ...]] = {
    Stage.INIT: (
        "┌─ checklist ─┐",
        "│ ✓ runtime   │",
        "│ ◐ model     │",
        "└─────────────┘",
    ),
    Stage.CAPTURE: (
        "┌─ browser ──────────┐",
        "│  ░░ network ░░ ▪▪  │",
        "│  listening…        │",
        "└────────────────────┘",
    ),
    Stage.FILTER: (
        "    ╲ requests ╱",
        "     ╲  api  ╱",
        "      ╲____╱",
        "     kept ↓",
    ),
    Stage.ENGINEER: (
        "  ┌ api_client ──┐",
        "  │ def fetch(): │",
        "  │   …          │",
        "  └──────────────┘",
    ),
    Stage.VERIFY: (
        "  ╭──────────╮",
        "  │ VERIFIED │",
        "  ╰──────────╯",
    ),
    Stage.EXPORT: (
        "  ╭─ client ─┬─ stub ─╮",
        "  │ ready    ┊  model │",
        "  ╰──────────┴────────╯",
    ),
}


def hero_lines(vm: StageViewModel, width: int = 40) -> list[str]:
    """Return framed motif lines for the active stage (or done export)."""
    stage = vm.current or Stage.EXPORT
    motif = HERO_MOTIFS.get(stage, ())
    title = headline_for(vm.current, vm.headline)
    return frame_lines(motif, title=title, width=width)
