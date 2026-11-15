"""Run pipeline stages and events for the Stage Shell vision layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Stage(str, Enum):
    """Ordered stages of a reverse-api run."""

    INIT = "init"
    CAPTURE = "capture"
    FILTER = "filter"
    ENGINEER = "engineer"
    VERIFY = "verify"
    EXPORT = "export"

    @property
    def label(self) -> str:
        return {
            Stage.INIT: "Init",
            Stage.CAPTURE: "Capture",
            Stage.FILTER: "Filter",
            Stage.ENGINEER: "Engineer",
            Stage.VERIFY: "Verify",
            Stage.EXPORT: "Export",
        }[self]


STAGES: tuple[Stage, ...] = (
    Stage.INIT,
    Stage.CAPTURE,
    Stage.FILTER,
    Stage.ENGINEER,
    Stage.VERIFY,
    Stage.EXPORT,
)


class StageStatus(str, Enum):
    PENDING = "pending"
    ACTIVE = "active"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


@dataclass(frozen=True)
class PipelineEvent:
    """Immutable event emitted when the pipeline changes."""

    stage: Stage
    status: StageStatus
    progress: float = 0.0
    message: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)
    failed: bool = False


@dataclass(frozen=True)
class PipelineSnapshot:
    """Immutable copy of tracker state for the vision layer."""

    current: Stage | None
    statuses: dict[Stage, StageStatus]
    progress: float
    message: str
    metrics: dict[str, Any]
    failed: bool = False


def _clamp(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else float(value)


class PipelineTracker:
    """Mutable state machine for a single run's stages."""

    def __init__(self) -> None:
        self._statuses: dict[Stage, StageStatus] = {s: StageStatus.PENDING for s in STAGES}
        self._statuses[Stage.INIT] = StageStatus.ACTIVE
        self._current: Stage | None = Stage.INIT
        self._progress = 0.0
        self._message = ""
        self._metrics: dict[str, Any] = {}
        self._failed = False
        self._skipped: set[Stage] = set()

    @property
    def current(self) -> Stage | None:
        return self._current

    @property
    def progress(self) -> float:
        return self._progress

    @property
    def message(self) -> str:
        return self._message

    @property
    def metrics(self) -> dict[str, Any]:
        return dict(self._metrics)

    @property
    def failed(self) -> bool:
        return self._failed

    def status(self, stage: Stage) -> StageStatus:
        return self._statuses[stage]

    def advance(self, stage: Stage, message: str = "") -> PipelineEvent:
        """Move to ``stage``, marking earlier non-skipped stages done."""
        if self._failed:
            self._failed = False
        target_idx = STAGES.index(stage)
        for i, s in enumerate(STAGES):
            if s in self._skipped:
                self._statuses[s] = StageStatus.SKIPPED
            elif i < target_idx:
                self._statuses[s] = StageStatus.DONE
            elif i == target_idx:
                self._statuses[s] = StageStatus.ACTIVE
            else:
                if self._statuses[s] not in (StageStatus.SKIPPED, StageStatus.DONE):
                    self._statuses[s] = StageStatus.PENDING
        self._current = stage
        self._progress = 0.0
        self._message = message
        self._metrics = {}
        return PipelineEvent(
            stage=stage,
            status=StageStatus.ACTIVE,
            progress=0.0,
            message=message,
            metrics={},
        )

    def set_progress(self, progress: float, metrics: dict[str, Any] | None = None, message: str | None = None) -> PipelineEvent:
        self._progress = _clamp(progress)
        if metrics is not None:
            self._metrics = dict(metrics)
        if message is not None:
            self._message = message
        stage = self._current or Stage.INIT
        return PipelineEvent(
            stage=stage,
            status=self._statuses.get(stage, StageStatus.ACTIVE),
            progress=self._progress,
            message=self._message,
            metrics=self.metrics,
        )

    def skip(self, stage: Stage, reason: str = "") -> PipelineEvent:
        self._skipped.add(stage)
        self._statuses[stage] = StageStatus.SKIPPED
        if reason:
            self._message = reason
        return PipelineEvent(
            stage=stage,
            status=StageStatus.SKIPPED,
            progress=self._progress,
            message=reason or self._message,
            metrics=self.metrics,
        )

    def fail(self, message: str) -> PipelineEvent:
        stage = self._current or Stage.INIT
        self._statuses[stage] = StageStatus.FAILED
        self._failed = True
        self._message = message
        return PipelineEvent(
            stage=stage,
            status=StageStatus.FAILED,
            progress=self._progress,
            message=message,
            metrics=self.metrics,
            failed=True,
        )

    def complete(self, message: str = "") -> PipelineEvent:
        for s in STAGES:
            if s in self._skipped:
                self._statuses[s] = StageStatus.SKIPPED
            else:
                self._statuses[s] = StageStatus.DONE
        self._current = None
        self._progress = 1.0
        self._failed = False
        if message:
            self._message = message
        return PipelineEvent(
            stage=Stage.EXPORT,
            status=StageStatus.DONE,
            progress=1.0,
            message=self._message,
            metrics=self.metrics,
        )

    def snapshot(self) -> PipelineSnapshot:
        return PipelineSnapshot(
            current=self._current,
            statuses={s: self._statuses[s] for s in STAGES},
            progress=self._progress,
            message=self._message,
            metrics=dict(self._metrics),
            failed=self._failed,
        )
