# rae desktop — install

## What you get

The Windows NSIS installer (`rae_0.1.0_x64-setup.exe`) installs:

- the **rae** desktop UI
- a bundled copy of the **reverse-api-engineer** Python package (under the app `resources/rae` folder)

## Requirements on each PC

1. **[uv](https://docs.astral.sh/uv/getting-started/installation/)** — used to run the Python engine  
2. **[Node.js LTS](https://nodejs.org/)** (includes `npx`) — needed for browser / OpenCode tooling  
3. Optional: **Ollama** or **llama.cpp** if you use local models  

After install, open **rae** from the Start menu. First launch may take a minute while `uv` syncs dependencies.

## Build the installer (developers)

```powershell
cd desktop
npm install
npm run dist
```

Installer output:

`desktop/src-tauri/target/release/bundle/nsis/rae_0.1.0_x64-setup.exe`

Override the Python package location with env `RAE_HOME` if needed.
