# Stage Shell — Implementation Plan

Make the reverse-api-engineer REPL a vision-led run experience: persistent stage rail, per-stage hero graphics, determinate loading bars, live strip — on top of the existing capture → HAR → engineer pipeline.

## Goals

1. Users always see **where they are** in the run (Init → Capture → Filter → Engineer → Verify → Export).
2. Progress feels **product-like**: bars, stage heroes, mint/pink/sky tokens — not a raw log dump.
3. Orchestration stays pure; vision is a **subscriber** of pipeline events (also feeds `--json-stream`).
4. First-run wizard reuses the same stage UI language.

## Non-goals (this milestone)

- Tauri/Electron desktop wrapper
- Rewriting capture adapters or engineer backends
- Cloud HAR upload
- Redesigning the marketing website

## Architecture

```
Pipeline (states + events)
    → VisionEngine (StageViewModel)
        → rail / bars / heroes
            → REPL header + spinner slot + optional strip
```

Reuse: `repl/`, `theme.py`, `MODE_COLORS`, boarding-pass `card()`, Bridge ledger.
Add: `pipeline.py`, `vision/` package.

## Phases

### Phase 1 — Pipeline model + VisionEngine (foundation)
- [x] `Stage` enum + ordered `STAGES`
- [x] `StageStatus`: pending | active | done | failed | skipped
- [x] `PipelineEvent` + `PipelineTracker` (advance, fail, progress 0..1, metrics)
- [x] `StageViewModel` (rail cells, progress, headline, strip lines, cta)
- [x] `VisionEngine.from_tracker()` / `sync()`
- Unit tests for transitions, progress clamp, view-model mapping

### Phase 2 — Rail + bars (render)
- [x] `vision/rail.py` — glyphs ○ ◐ ● ✕, connectors, mode accent
- [x] `vision/bars.py` — determinate block bar + indeterminate pulse (existing `PULSE`)
- [x] Plain-text + FormattedText helpers for prompt_toolkit
- Reduced-motion / narrow-terminal fallbacks
- Unit tests for glyph state, bar fill %, width clamp

### Phase 3 — Heroes (graphics)
- [x] `vision/heroes.py` — one canvas per stage (Init checklist, Capture browser, Filter funnel, Engineer code, Verify stamp, Export boarding-pass tease)
- [x] `vision/scenes.py` — shared block drawing
- [x] `vision/copy.py` — short headlines
- Snapshot-style unit tests (string contains key motifs)
- [ ] Optional: paint heroes into spinner area (follow-up)

### Phase 4 — REPL wiring
- [x] Extend `SessionState` with `pipeline: PipelineTracker | None`
- [x] Show stage rail in/near header while `st.running`
- [x] Enhance `spinner()` area: progress bar + headline under flap tape
- [x] Bridge/LedgerUI hooks: `pipeline_advance`, `pipeline_progress`, start on `header`
- Integration tests: SessionState + VisionEngine + rail render without Application

### Phase 5 — Emit progress from real flows
- [x] Heuristic advances from tool kinds (browser → capture, network → filter, write → engineer, run/verify → verify)
- [x] `report_client_verified` → Verify + Export
- [x] `success()` → Export progress
- [ ] Manual HAR path: precise request counts from browser module
- [ ] Dedicated HAR filter/ranker stage before engineer
- Keep chrome-mcp paths honest (no HAR → skip Filter or mark N/A)

### Phase 6 — First-run wizard → see `docs/plans/gui-shell.plan.md`
- [x] `onboarding_complete` config flag + `rae doctor` (Python API)
- [ ] Desktop GUI wizard + embedded CLI (Tauri)

## File map

```
docs/plans/stage-shell.plan.md
src/reverse_api/pipeline.py
src/reverse_api/vision/
  __init__.py
  engine.py
  rail.py
  bars.py
  heroes.py
  scenes.py
  copy.py
tests/vision/
  test_pipeline.py
  test_engine.py
  test_rail.py
  test_bars.py
  test_heroes.py
  test_repl_wiring.py
```

## Acceptance criteria

- During a run, user sees a stage rail that advances without reading the ledger.
- Capture/Engineer show a **percent or fractional** bar when metrics exist.
- Idle REPL unchanged in spirit (logo header); stage chrome appears when a run is active.
- All new modules ≥80% unit coverage; no secrets in events.
- `NO_COLOR` / narrow width: rail degrades to `Init > Capture > …` text.

## Implementation order

Start Phase 1 → 2 → 4 (thin wire) → 3 → 5 → 6 so the rail is visible early, heroes polish later.
