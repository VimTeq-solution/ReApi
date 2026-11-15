"""Unit tests for stage rail rendering."""

from __future__ import annotations

from reverse_api.pipeline import PipelineTracker, Stage, StageStatus
from reverse_api.vision.engine import VisionEngine
from reverse_api.vision.rail import (
    GLYPH_ACTIVE,
    GLYPH_DONE,
    GLYPH_FAILED,
    GLYPH_PENDING,
    GLYPH_SKIPPED,
    glyph_for,
    render_rail_plain,
    render_rail_rows,
)


class TestGlyphs:
    def test_glyph_map(self) -> None:
        assert glyph_for(StageStatus.PENDING) == GLYPH_PENDING
        assert glyph_for(StageStatus.ACTIVE) == GLYPH_ACTIVE
        assert glyph_for(StageStatus.DONE) == GLYPH_DONE
        assert glyph_for(StageStatus.FAILED) == GLYPH_FAILED
        assert glyph_for(StageStatus.SKIPPED) == GLYPH_SKIPPED


class TestRailRender:
    def test_plain_includes_all_labels(self) -> None:
        vm = VisionEngine.from_tracker(PipelineTracker(), mode="agent").view()
        plain = render_rail_plain(vm)
        for label in ("Init", "Capture", "Filter", "Engineer", "Verify", "Export"):
            assert label in plain

    def test_active_glyph_on_current(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.FILTER)
        vm = VisionEngine.from_tracker(tracker, mode="agent").view()
        plain = render_rail_plain(vm)
        assert f"{GLYPH_ACTIVE} Filter" in plain or f"{GLYPH_ACTIVE}Filter" in plain.replace(" ", "")
        assert GLYPH_DONE in plain  # Init/Capture done

    def test_failed_glyph(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.CAPTURE)
        tracker.fail("boom")
        vm = VisionEngine.from_tracker(tracker, mode="agent").view()
        assert GLYPH_FAILED in render_rail_plain(vm)

    def test_narrow_fallback(self) -> None:
        vm = VisionEngine.from_tracker(PipelineTracker(), mode="agent").view()
        narrow = render_rail_plain(vm, width=20)
        assert ">" in narrow or "·" in narrow
        assert "Init" in narrow

    def test_rows_are_styled_tuples(self) -> None:
        vm = VisionEngine.from_tracker(PipelineTracker(), mode="manual").view()
        rows = render_rail_rows(vm, accent="#7ec99a")
        assert rows
        assert all(isinstance(style, str) and isinstance(text, str) for style, text in rows)
