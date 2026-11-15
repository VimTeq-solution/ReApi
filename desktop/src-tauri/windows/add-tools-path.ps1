param(
  [Parameter(Mandatory = $true)]
  [string]$ToolsRoot,
  [switch]$Remove
)

$ErrorActionPreference = "Stop"
$uv = Join-Path $ToolsRoot "uv"
$node = Join-Path $ToolsRoot "node"

function Get-UserPathParts {
  $user = [Environment]::GetEnvironmentVariable("Path", "User")
  if ([string]::IsNullOrWhiteSpace($user)) { return @() }
  return @($user -split ";" | Where-Object { $_ -and $_.Trim() })
}

$parts = Get-UserPathParts | Where-Object { $_ -ne $uv -and $_ -ne $node }

if (-not $Remove) {
  if (-not (Test-Path (Join-Path $uv "uv.exe"))) {
    throw "uv.exe not found under $uv"
  }
  if (-not (Test-Path (Join-Path $node "node.exe"))) {
    throw "node.exe not found under $node"
  }
  $parts = @($uv, $node) + $parts
  Write-Host "Adding to user PATH:`n  $uv`n  $node"
} else {
  Write-Host "Removing uv/node entries from user PATH (if present)"
}

[Environment]::SetEnvironmentVariable("Path", ($parts -join ";"), "User")
Write-Host "User PATH updated"
