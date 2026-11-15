"""Unit tests for pipeline stages and tracker."""

from __future__ import annotations

import pytest

from reverse_api.pipeline import (
    STAGES,
    PipelineEvent,
    PipelineTracker,
    Stage,
    StageStatus,
)


class TestStages:
    def test_ordered_stages(self) -> None:
        assert STAGES == (
            Stage.INIT,
            Stage.CAPTURE,
            Stage.FILTER,
            Stage.ENGINEER,
            Stage.VERIFY,
            Stage.EXPORT,
        )

    def test_stage_labels(self) -> None:
        assert Stage.CAPTURE.label == "Capture"
        assert Stage.ENGINEER.label == "Engineer"


class TestPipelineTracker:
    def test_starts_at_init_active(self) -> None:
        t = PipelineTracker()
        assert t.current == Stage.INIT
        assert t.status(Stage.INIT) == StageStatus.ACTIVE
        assert t.status(Stage.CAPTURE) == StageStatus.PENDING
        assert t.progress == 0.0

    def test_advance_completes_prior_and_activates_next(self) -> None:
        t = PipelineTracker()
        ev = t.advance(Stage.CAPTURE, message="Opening browser")
        assert isinstance(ev, PipelineEvent)
        assert ev.stage == Stage.CAPTURE
        assert t.status(Stage.INIT) == StageStatus.DONE
        assert t.status(Stage.CAPTURE) == StageStatus.ACTIVE
        assert t.current == Stage.CAPTURE
        assert t.message == "Opening browser"

    def test_advance_skips_forward_marking_intermediates_done(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.ENGINEER)
        assert t.status(Stage.INIT) == StageStatus.DONE
        assert t.status(Stage.CAPTURE) == StageStatus.DONE
        assert t.status(Stage.FILTER) == StageStatus.DONE
        assert t.status(Stage.ENGINEER) == StageStatus.ACTIVE

    def test_set_progress_clamps(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.CAPTURE)
        t.set_progress(0.5, metrics={"requests": 10})
        assert t.progress == 0.5
        assert t.metrics["requests"] == 10
        t.set_progress(1.5)
        assert t.progress == 1.0
        t.set_progress(-0.2)
        assert t.progress == 0.0

    def test_fail_marks_current_failed(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.CAPTURE)
        ev = t.fail("browser crashed")
        assert t.status(Stage.CAPTURE) == StageStatus.FAILED
        assert ev.failed is True
        assert t.message == "browser crashed"

    def test_complete_marks_all_done(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.EXPORT)
        t.complete(message="Client ready")
        assert all(t.status(s) == StageStatus.DONE for s in STAGES)
        assert t.progress == 1.0
        assert t.current is None

    def test_skip_stage(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.CAPTURE)
        t.skip(Stage.FILTER, reason="no HAR")
        t.advance(Stage.ENGINEER)
        assert t.status(Stage.FILTER) == StageStatus.SKIPPED
        assert t.status(Stage.ENGINEER) == StageStatus.ACTIVE

    def test_snapshot_is_immutable_copy(self) -> None:
        t = PipelineTracker()
        t.advance(Stage.CAPTURE)
        t.set_progress(0.3, metrics={"requests": 3})
        snap = t.snapshot()
        t.set_progress(0.9, metrics={"requests": 99})
        assert snap.progress == 0.3
        assert snap.metrics["requests"] == 3
        assert snap.statuses[Stage.CAPTURE] == StageStatus.ACTIVE


class TestPipelineEvent:
    def test_event_fields(self) -> None:
        ev = PipelineEvent(
            stage=Stage.FILTER,
            status=StageStatus.ACTIVE,
            progress=0.25,
            message="Ranking requests",
            metrics={"kept": 12},
        )
        assert ev.stage == Stage.FILTER
        assert not ev.failed
        assert ev.metrics["kept"] == 12
