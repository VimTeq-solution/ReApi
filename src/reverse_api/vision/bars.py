"""Determinate and pulse progress bars for the Stage Shell."""

from __future__ import annotations

from reverse_api.repl.style import PULSE
from reverse_api.theme import COLOR_INK_SOFT, COLOR_PRIMARY, THEME_DIM


def _clamp(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else float(value)


def render_bar_plain(
    progress: float,
    label: str = "",
    width: int = 40,
    filled_char: str = "█",
    empty_char: str = "░",
) -> str:
    """ASCII progress bar with optional label and percent."""
    p = _clamp(progress)
    pct = f"{int(round(p * 100))}%"
    prefix = f"{label} " if label else ""
    # Reserve room for prefix + space + percent
    bar_width = max(4, width - len(prefix) - len(pct) - 1)
    filled = int(round(p * bar_width))
    filled = min(bar_width, max(0, filled))
    bar = filled_char * filled + empty_char * (bar_width - filled)
    return f"{prefix}{bar} {pct}"


def render_bar_rows(
    progress: float,
    label: str = "",
    accent: str = COLOR_PRIMARY,
    width: int = 48,
) -> list[tuple[str, str]]:
    """Styled fragments for a determinate bar."""
    p = _clamp(progress)
    pct = f"{int(round(p * 100))}%"
    out: list[tuple[str, str]] = [("fg:" + THEME_DIM, " ")]
    if label:
        out.append((f"fg:{COLOR_INK_SOFT}", f"{label} "))
    used = sum(len(t) for _, t in out) + len(pct) + 1
    bar_width = max(4, width - used)
    filled = min(bar_width, max(0, int(round(p * bar_width))))
    if filled:
        out.append((f"fg:{accent}", "█" * filled))
    if bar_width - filled:
        out.append((f"fg:{THEME_DIM}", "░" * (bar_width - filled)))
    out.append((f"fg:{THEME_DIM}", f" {pct}"))
    return out


def pulse_frame(tick: int, width: int = 16, chars: str = "▪▫") -> str:
    """Indeterminate pulse when progress cannot be estimated."""
    if width <= 0:
        return ""
    # Prefer design-system pulse colors via index; pattern is positional.
    _ = PULSE
    out = []
    for i in range(width):
        out.append(chars[0] if (i - tick) % 7 == 0 else chars[1])
    return "".join(out)
