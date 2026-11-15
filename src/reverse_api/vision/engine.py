"""Maps pipeline snapshots into a StageViewModel for the Stage Shell."""

from __future__ import annotations

from dataclasses import dataclass, field

from reverse_api.pipeline import (
    STAGES,
    PipelineSnapshot,
    PipelineTracker,
    Stage,
    StageStatus,
)
from reverse_api.vision.copy import headline_for


@dataclass(frozen=True)
class RailCell:
    stage: Stage
    status: StageStatus

    @property
    def label(self) -> str:
        return self.stage.label


@dataclass(frozen=True)
class StageViewModel:
    """Everything the REPL needs to paint the stage shell."""

    rail: tuple[RailCell, ...]
    current: Stage | None
    progress: float
    headline: str
    bar_label: str
    strip: tuple[str, ...] = ()
    mode: str = "agent"
    failed: bool = False
    cta: str = ""
    metrics: dict = field(default_factory=dict)


def _strip_lines(metrics: dict, progress: float) -> tuple[str, ...]:
    parts: list[str] = []
    if "requests" in metrics:
        line = f"{metrics['requests']} requests"
        if "xhr" in metrics:
            line += f" · {metrics['xhr']} XHR"
        if "graphql" in metrics:
            line += f" · {metrics['graphql']} GraphQL"
        parts.append(line)
    elif "kept" in metrics or "dropped" in metrics:
        kept = metrics.get("kept", 0)
        dropped = metrics.get("dropped", 0)
        parts.append(f"{kept} kept · {dropped} dropped")
    elif "files" in metrics:
        parts.append(f"{metrics['files']} files")
    if progress and "requests" not in metrics and "kept" not in metrics and "files" not in metrics:
        parts.append(f"{int(progress * 100)}%")
    return tuple(parts)


def view_model_from_snapshot(snap: PipelineSnapshot, mode: str = "agent") -> StageViewModel:
    rail = tuple(RailCell(stage=s, status=snap.statuses[s]) for s in STAGES)
    current = snap.current
    label = current.label.upper() if current else "DONE"
    return StageViewModel(
        rail=rail,
        current=current,
        progress=snap.progress if current is not None else 1.0,
        headline=headline_for(current, snap.message),
        bar_label=label,
        strip=_strip_lines(snap.metrics, snap.progress),
        mode=mode,
        failed=snap.failed,
        cta="esc stops" if current is not None and not snap.failed else "",
        metrics=dict(snap.metrics),
    )


class VisionEngine:
    """Subscriber that turns a PipelineTracker into a StageViewModel."""

    def __init__(self, mode: str = "agent") -> None:
        self._mode = mode
        self._vm = view_model_from_snapshot(PipelineTracker().snapshot(), mode=mode)

    @classmethod
    def from_tracker(cls, tracker: PipelineTracker, mode: str = "agent") -> VisionEngine:
        engine = cls(mode=mode)
        engine.sync(tracker)
        return engine

    def sync(self, tracker: PipelineTracker) -> StageViewModel:
        self._vm = view_model_from_snapshot(tracker.snapshot(), mode=self._mode)
        return self._vm

    def view(self) -> StageViewModel:
        return self._vm
