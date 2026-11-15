# rae desktop — install

## What the setup.exe installs

The Windows NSIS installer (`rae_*_x64-setup.exe`) installs:

- the **rae** desktop UI
- the **reverse-api-engineer** Python package (`resources/rae`)
- portable **uv** (`resources/tools/uv`)
- portable **Node.js LTS** with `npx` (`resources/tools/node`)
- user **PATH** entries for those tools (so shells and doctor checks find them)

No separate uv / Node install is required on target PCs.

## After install

1. Open **rae** from the Start menu  
2. First launch may take a minute while `uv` syncs Python dependencies  
3. Optional: install **Ollama** or **llama.cpp** only if you want local models  

## Build the installer (developers)

```powershell
cd desktop
npm install
npm run dist
```

First build downloads uv + Node.js LTS into `desktop/.tool-cache/` (cached for later builds).

Installer output:

`desktop/src-tauri/target/release/bundle/nsis/rae_0.1.0_x64-setup.exe`

Override the Python package location with env `RAE_HOME` if needed.
