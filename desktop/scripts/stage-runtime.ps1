# Stage the Python package next to the Tauri binary so installed apps can
# `uv run reverse-api-engineer` without a separate clone.
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$dest = Join-Path $PSScriptRoot "..\src-tauri\resources\rae"
Write-Host "Staging runtime from $root -> $dest"

if (Test-Path $dest) {
  Remove-Item -Recurse -Force $dest
}
New-Item -ItemType Directory -Path $dest | Out-Null
New-Item -ItemType Directory -Path (Join-Path $dest "src") | Out-Null

Copy-Item (Join-Path $root "pyproject.toml") $dest
Copy-Item (Join-Path $root "uv.lock") $dest
Copy-Item (Join-Path $root "README.md") $dest
Copy-Item (Join-Path $root "LICENSE") $dest
Copy-Item (Join-Path $root ".python-version") $dest -ErrorAction SilentlyContinue
Copy-Item -Recurse (Join-Path $root "src\reverse_api") (Join-Path $dest "src\reverse_api")

# Drop caches / local junk from the copy
Get-ChildItem -Path $dest -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $dest -Recurse -File -Filter "*.pyc" | Remove-Item -Force -ErrorAction SilentlyContinue

Write-Host "Staged runtime OK"
