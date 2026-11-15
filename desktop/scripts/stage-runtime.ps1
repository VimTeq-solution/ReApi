# Stage Python package + portable uv + Node.js LTS into Tauri resources
# so the NSIS setup.exe installs everything needed to run rae.
$ErrorActionPreference = "Stop"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
$resources = Join-Path $PSScriptRoot "..\src-tauri\resources"
$raeDest = Join-Path $resources "rae"
$toolsDest = Join-Path $resources "tools"
$cache = Join-Path $PSScriptRoot "..\.tool-cache"

Write-Host "Staging runtime from $root"

function Ensure-Dir([string]$Path) {
  if (-not (Test-Path $Path)) {
    New-Item -ItemType Directory -Path $Path | Out-Null
  }
}

function Download-File([string]$Url, [string]$OutFile) {
  Write-Host "  Downloading $Url"
  $tmp = "$OutFile.partial"
  if (Test-Path $tmp) { Remove-Item -Force $tmp }
  Invoke-WebRequest -Uri $Url -OutFile $tmp -UseBasicParsing
  Move-Item -Force $tmp $OutFile
}

Ensure-Dir $cache
Ensure-Dir $resources

# --- Python package ---
Write-Host "[1/3] reverse-api-engineer package"
if (Test-Path $raeDest) { Remove-Item -Recurse -Force $raeDest }
Ensure-Dir (Join-Path $raeDest "src")
Copy-Item (Join-Path $root "pyproject.toml") $raeDest
Copy-Item (Join-Path $root "uv.lock") $raeDest
Copy-Item (Join-Path $root "README.md") $raeDest
Copy-Item (Join-Path $root "LICENSE") $raeDest
Copy-Item (Join-Path $root ".python-version") $raeDest -ErrorAction SilentlyContinue
Copy-Item -Recurse (Join-Path $root "src\reverse_api") (Join-Path $raeDest "src\reverse_api")
Get-ChildItem -Path $raeDest -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $raeDest -Recurse -File -Filter "*.pyc" | Remove-Item -Force -ErrorAction SilentlyContinue

# --- uv (Windows x64) ---
Write-Host "[2/3] uv (Windows x64)"
$uvZip = Join-Path $cache "uv-x86_64-pc-windows-msvc.zip"
$uvUrl = "https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip"
if (-not (Test-Path $uvZip)) {
  Download-File $uvUrl $uvZip
}
$uvDir = Join-Path $toolsDest "uv"
if (Test-Path $uvDir) { Remove-Item -Recurse -Force $uvDir }
Ensure-Dir $uvDir
Expand-Archive -Path $uvZip -DestinationPath $uvDir -Force
$foundUv = Get-ChildItem -Path $uvDir -Recurse -Filter "uv.exe" | Select-Object -First 1
if (-not $foundUv) { throw "uv.exe missing after extract" }
$uvTarget = Join-Path $uvDir "uv.exe"
if ((Resolve-Path $foundUv.FullName).Path -ne (Resolve-Path $uvTarget -ErrorAction SilentlyContinue).Path) {
  Copy-Item $foundUv.FullName $uvTarget -Force
  $uvx = Join-Path $foundUv.DirectoryName "uvx.exe"
  if (Test-Path $uvx) { Copy-Item $uvx (Join-Path $uvDir "uvx.exe") -Force }
}
if (-not (Test-Path $uvTarget)) { throw "uv.exe missing after normalize" }
Write-Host ("  uv -> " + $uvTarget)

# --- Node.js LTS (Windows x64 zip) ---
Write-Host "[3/3] Node.js LTS (Windows x64)"
$indexPath = Join-Path $cache "nodejs-index.json"
Download-File "https://nodejs.org/dist/index.json" $indexPath
$releases = Get-Content $indexPath -Raw | ConvertFrom-Json
$lts = $releases | Where-Object { $_.lts -ne $false } | Select-Object -First 1
if (-not $lts) { throw "Could not resolve Node.js LTS from nodejs.org" }
$nodeVer = $lts.version.TrimStart("v")
$nodeName = "node-v$nodeVer-win-x64"
$nodeZip = Join-Path $cache "$nodeName.zip"
$nodeUrl = "https://nodejs.org/dist/v$nodeVer/$nodeName.zip"
Write-Host ("  Using Node.js v" + $nodeVer + " (LTS: " + $lts.lts + ")")
if (-not (Test-Path $nodeZip)) {
  Download-File $nodeUrl $nodeZip
}
$nodeDir = Join-Path $toolsDest "node"
if (Test-Path $nodeDir) { Remove-Item -Recurse -Force $nodeDir }
$nodeExtract = Join-Path $cache "node-extract"
if (Test-Path $nodeExtract) { Remove-Item -Recurse -Force $nodeExtract }
Ensure-Dir $nodeExtract
Expand-Archive -Path $nodeZip -DestinationPath $nodeExtract -Force
$extracted = Join-Path $nodeExtract $nodeName
if (-not (Test-Path (Join-Path $extracted "node.exe"))) {
  $extracted = Get-ChildItem $nodeExtract -Directory | Select-Object -First 1 -ExpandProperty FullName
}
Copy-Item -Recurse $extracted $nodeDir
if (-not (Test-Path (Join-Path $nodeDir "node.exe"))) {
  throw "node.exe missing after extract"
}
if (-not (Test-Path (Join-Path $nodeDir "npx.cmd"))) {
  Write-Warning "npx.cmd not found next to node.exe - check Node zip layout"
}
Write-Host ("  node -> " + (Join-Path $nodeDir "node.exe"))

$uvVer = & (Join-Path $uvDir "uv.exe") --version 2>$null
$stamp = Get-Date -Format o
$versionLines = @(
  ("uv=" + $uvVer)
  ("node=" + $nodeVer)
  ("staged=" + $stamp)
)
Set-Content -Path (Join-Path $toolsDest "VERSION.txt") -Value $versionLines -Encoding UTF8

Write-Host "Staged runtime + tools OK"
Write-Host ("  " + $raeDest)
Write-Host ("  " + $toolsDest)
