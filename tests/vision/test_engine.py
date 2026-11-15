"""Unit tests for VisionEngine / StageViewModel."""

from __future__ import annotations

import pytest

from reverse_api.pipeline import PipelineTracker, Stage, StageStatus
from reverse_api.vision.engine import VisionEngine


class TestVisionEngine:
    def test_from_fresh_tracker(self) -> None:
        engine = VisionEngine.from_tracker(PipelineTracker(), mode="agent")
        vm = engine.view()
        assert vm.current == Stage.INIT
        assert len(vm.rail) == 6
        assert vm.rail[0].stage == Stage.INIT
        assert vm.rail[0].status == StageStatus.ACTIVE
        assert vm.rail[1].status == StageStatus.PENDING
        assert 0.0 <= vm.progress <= 1.0
        assert vm.headline
        assert vm.mode == "agent"

    def test_apply_advance_updates_rail(self) -> None:
        tracker = PipelineTracker()
        engine = VisionEngine.from_tracker(tracker, mode="manual")
        tracker.advance(Stage.CAPTURE, message="Listening to the network")
        engine.sync(tracker)
        vm = engine.view()
        assert vm.current == Stage.CAPTURE
        assert vm.rail[0].status == StageStatus.DONE
        assert vm.rail[1].status == StageStatus.ACTIVE
        assert "network" in vm.headline.lower() or "Listening" in vm.headline
        assert vm.mode == "manual"

    def test_progress_and_strip(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.CAPTURE)
        tracker.set_progress(0.62, metrics={"requests": 47, "xhr": 12})
        engine = VisionEngine.from_tracker(tracker, mode="agent")
        vm = engine.view()
        assert vm.progress == pytest.approx(0.62)
        assert any("47" in line for line in vm.strip)
        assert vm.bar_label  # e.g. CAPTURE

    def test_failed_stage_in_rail(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.CAPTURE)
        tracker.fail("browser crashed")
        engine = VisionEngine.from_tracker(tracker, mode="agent")
        vm = engine.view()
        assert vm.rail[1].status == StageStatus.FAILED
        assert vm.failed is True

    def test_complete_export(self) -> None:
        tracker = PipelineTracker()
        tracker.advance(Stage.EXPORT)
        tracker.complete("Client ready")
        engine = VisionEngine.from_tracker(tracker, mode="engineer")
        vm = engine.view()
        assert all(cell.status == StageStatus.DONE for cell in vm.rail)
        assert vm.current is None
        assert vm.progress == 1.0
