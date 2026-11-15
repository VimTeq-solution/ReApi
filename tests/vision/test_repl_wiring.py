"""Integration: SessionState + pipeline + rail render during a run."""

from __future__ import annotations

from reverse_api.pipeline import PipelineTracker, Stage, StageStatus
from reverse_api.repl.view import LedgerView, SessionState
from reverse_api.repl.transcript import Transcript
from reverse_api.vision.engine import VisionEngine
from reverse_api.vision.rail import GLYPH_ACTIVE, render_rail_plain


def _transcript() -> Transcript:
    return Transcript(on_link=lambda _target: None)


def test_session_state_holds_pipeline() -> None:
    st = SessionState()
    assert st.pipeline is None
    st.pipeline = PipelineTracker()
    st.pipeline.advance(Stage.CAPTURE)
    assert st.pipeline.current == Stage.CAPTURE


def test_header_rows_include_rail_while_running() -> None:
    st = SessionState(mode="agent", running=True)
    st.pipeline = PipelineTracker()
    st.pipeline.advance(Stage.CAPTURE, message="Listening to the network")
    view = LedgerView(st, _transcript())
    rows = view.header_rows(theta=0.0)
    flat = "".join(text for row in rows for _, text in row)
    assert "Capture" in flat
    assert GLYPH_ACTIVE in flat or "◐" in flat


def test_header_rows_idle_have_no_rail() -> None:
    st = SessionState(mode="agent", running=False)
    view = LedgerView(st, _transcript())
    rows = view.header_rows(theta=0.0)
    flat = "".join(text for row in rows for _, text in row)
    assert "Capture" not in flat
    assert "rae" in flat


def test_spinner_includes_progress_bar_when_pipeline_active() -> None:
    st = SessionState(mode="manual", running=True, verb="browsing", host="example.com")
    st.pipeline = PipelineTracker()
    st.pipeline.advance(Stage.CAPTURE)
    st.pipeline.set_progress(0.4, metrics={"requests": 20})
    view = LedgerView(st, _transcript())
    text = "".join(t for _, t in view.spinner())
    assert "CAPTURE" in text or "40%" in text or "█" in text


def test_vision_engine_matches_session_pipeline() -> None:
    st = SessionState(mode="engineer")
    st.pipeline = PipelineTracker()
    st.pipeline.advance(Stage.ENGINEER)
    engine = VisionEngine.from_tracker(st.pipeline, mode=st.mode)
    plain = render_rail_plain(engine.view())
    assert "Engineer" in plain
    assert engine.view().rail[3].status == StageStatus.ACTIVE
