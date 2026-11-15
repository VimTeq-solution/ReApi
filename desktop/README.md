# rae desktop

Guided first-run wizard + workspace for [reverse-api-engineer](https://reverseapi.dev).

## What it does

1. **Welcome** → explain the product  
2. **API key** → paste `ANTHROPIC_API_KEY` for this session  
3. **Chrome** → open `chrome://inspect/#remote-debugging` and wait for auto-connect  
4. **Verify** → `rae doctor --strict`  
5. **Shell** → launch the CLI (embedded PTY coming next; today opens Windows Terminal)

## Dev

From repo root (Python package must be runnable via `uv`):

```bash
cd desktop
npm install
npm run tauri dev
```

Doctor IPC runs:

```bash
uv run reverse-api-engineer doctor --json --strict
```

## Layout

- `src/` — React wizard / workspace  
- `src-tauri/` — Tauri commands (`doctor`, `open_chrome_remote_debugging`, `launch_cli_external`, …)  
- Python onboarding lives in `../src/reverse_api/onboarding.py`
