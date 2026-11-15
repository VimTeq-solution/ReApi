"""Unit tests for stage hero motifs."""

from __future__ import annotations

from reverse_api.pipeline import PipelineTracker, Stage
from reverse_api.vision.engine import VisionEngine
from reverse_api.vision.heroes import hero_lines


class TestHeroes:
    def test_capture_motif(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.CAPTURE)
        lines = hero_lines(VisionEngine.from_tracker(tracker).view())
        joined = "\n".join(lines)
        assert "browser" in joined.lower() or "network" in joined.lower()

    def test_filter_funnel(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.FILTER)
        joined = "\n".join(hero_lines(VisionEngine.from_tracker(tracker).view()))
        assert "api" in joined.lower() or "kept" in joined.lower()

    def test_verify_stamp(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.VERIFY)
        joined = "\n".join(hero_lines(VisionEngine.from_tracker(tracker).view()))
        assert "VERIFIED" in joined

    def test_export_boarding_pass(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.EXPORT)
        joined = "\n".join(hero_lines(VisionEngine.from_tracker(tracker).view()))
        assert "client" in joined.lower()
