"""Unit tests for progress bars."""

from __future__ import annotations

from reverse_api.vision.bars import pulse_frame, render_bar_plain, render_bar_rows


class TestBars:
    def test_empty_and_full(self) -> None:
        assert "0%" in render_bar_plain(0.0, label="CAPTURE", width=40)
        assert "100%" in render_bar_plain(1.0, label="CAPTURE", width=40)
        empty = render_bar_plain(0.0, label="X", width=30, filled_char="█", empty_char="░")
        full = render_bar_plain(1.0, label="X", width=30, filled_char="█", empty_char="░")
        assert "█" not in empty.split("%")[0].split("X")[-1] or empty.count("█") == 0
        assert "░" not in full or full.count("░") < full.count("█")

    def test_half_fill(self) -> None:
        plain = render_bar_plain(0.5, label="FILTER", width=40)
        assert "50%" in plain
        assert "FILTER" in plain
        assert "█" in plain
        assert "░" in plain

    def test_clamps(self) -> None:
        assert "100%" in render_bar_plain(2.0, label="A", width=20)
        assert "0%" in render_bar_plain(-1.0, label="A", width=20)

    def test_rows_include_label(self) -> None:
        rows = render_bar_rows(0.33, label="ENGINEER", accent="#ff3d8b", width=48)
        text = "".join(t for _, t in rows)
        assert "ENGINEER" in text
        assert "33%" in text

    def test_pulse_cycles(self) -> None:
        a = pulse_frame(0, width=8)
        b = pulse_frame(3, width=8)
        assert len(a) == 8
        assert a != b or pulse_frame(1, width=8) != a
