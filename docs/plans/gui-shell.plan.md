# GUI Shell — Implementation Plan

Desktop app that **guides first-time setup**, then embeds the existing `reverse-api-engineer` conversation (PTY) inside the window. Python stays the brain; the GUI is a thin Tauri shell.

## Product flow

```text
┌─────────────────────────────────────────────────────────┐
│  rae Desktop                                            │
│  ┌─ Wizard (first launch) ────────────────────────────┐ │
│  │ 1 Welcome                                          │ │
│  │ 2 Choose SDK + set credentials                     │ │
│  │ 3 Enable Chrome remote debugging (guided)          │ │
│  │ 4 Runtime checks (Node, npx, Chrome, auth)         │ │
│  │ 5 Ready → open workspace                           │ │
│  └────────────────────────────────────────────────────┘ │
│  ┌─ Workspace ────────────────────────────────────────┐ │
│  │  Left: stage rail / run status (optional)          │ │
│  │  Main: embedded terminal → reverse-api-engineer    │ │
│  │  Side: Chrome setup help, docs links, doctor       │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

## Architecture

```mermaid
flowchart TB
  GUI[Tauri + React UI]
  Wizard[Onboarding wizard]
  Term[xterm.js + PTY]
  Doctor[rae doctor --json]
  CLI[reverse-api-engineer REPL]
  Chrome[Chrome :9222]

  GUI --> Wizard
  Wizard --> Doctor
  Wizard -->|onboarding_complete| Term
  Term -->|spawn| CLI
  CLI --> Chrome
  Doctor -->|checks| Auth[API key / SDK]
  Doctor -->|checks| Chrome
```

| Layer | Tech | Responsibility |
|---|---|---|
| **Desktop shell** | Tauri 2 + React + Vite | Window, wizard UI, embed terminal |
| **Terminal** | xterm.js + portable PTY (Tauri side) | Real TTY for the REPL |
| **Core** | Existing Python package | Capture, engineer, Stage Shell |
| **Doctor** | New `onboarding` module + `doctor` CLI | Auth / Node / Chrome checks as JSON |
| **Config** | `~/.reverse-api/config.json` + env | SDK, provider, `onboarding_complete` |

**Do not** rewrite the REPL in React. Embed it.

## Wizard steps (guided)

1. **Welcome** — brand + what rae does  
2. **Model** — Cloud API key (Claude) **or** local server (Ollama / llama.cpp): pick provider → port → discover models → save  
3. **Credentials** — cloud: set `ANTHROPIC_API_KEY` for the app session; local: persist `sdk=opencode` + provider/model/base URL; never commit keys; never log them  
4. **Chrome** — open `chrome://inspect/#remote-debugging`, checklist, live poll `doctor` until `chrome-mcp:auto-connect` is ok  
5. **Verify** — run full doctor; block “Finish” until auth + node ok (Chrome warn if using `auto` / headless)  
6. **Launch** — set `onboarding_complete: true`, open workspace with embedded CLI  

## Phases

### G1 — Doctor / onboarding API (Python)
- [x] `onboarding.py` + chrome setup guide
- [x] `OnboardingReport` / doctor JSON schema
- [x] Persist `onboarding_complete`
- [x] CLI: `reverse-api-engineer doctor [--json] [--strict] [--mark-complete]`
- [x] Unit tests

### G2 — Tauri app scaffold
- [x] `desktop/` — Tauri 2 + React + Vite
- [x] Design tokens (cream / pink)
- [x] Wizard + workspace screens
- [x] IPC: `doctor`, `open_chrome_remote_debugging`, `mark_onboarding_complete`, `launch_cli_external`

### G3 — Wizard UI
- [x] Step rail (Welcome → API key → Chrome → Verify → Shell)
- [x] Credential form + doctor status
- [x] Chrome guide + recheck
- [ ] Persist API key to OS secret store (optional)

### G4 — Embedded shell
- [ ] Spawn `uv run reverse-api-engineer` with **PTY** inside xterm.js
- [x] Temporary: launch external Windows Terminal with session env
- [ ] Resize on window resize
- [ ] “New session” / “Clear” actions

### G5 — Polish
- Re-open wizard from Settings
- Stage rail mirror via `--json-stream` (optional later)
- Installers (msi / dmg)

## Security

- No hardcoded secrets  
- API keys only in env / OS secret store; mask in UI  
- Doctor messages must not echo key values  
- Chrome remote debugging is local-only; warn users in the wizard copy  

## Acceptance

- Fresh install: wizard → set key → enable Chrome → doctor green → REPL usable inside app  
- Returning user: skip wizard, land on embedded CLI  
- `rae doctor --json` usable by GUI and CI  

## Relationship to Stage Shell

Stage Shell (CLI vision) stays. GUI wraps it: wizard outside the PTY, stage rail still inside the REPL (and later optionally mirrored in the GUI chrome).
