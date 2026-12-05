[CmdletBinding()]
param(
    [switch]$NoLaunch,
    [switch]$FullWallpaper
)

$ErrorActionPreference = "Stop"
$root = if (Test-Path -LiteralPath (Join-Path $PSScriptRoot "engine\ascii_wallpaper.pyw")) {
    $PSScriptRoot
} else {
    Split-Path -Parent $PSScriptRoot
}
$env:PYTHONUTF8 = "1"

$pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
$python = if ($pythonCommand) {
    $pythonCommand.Source
} else {
    $null
}
if (-not $python) {
    throw "Python was not found on PATH."
}

& $python -c "import tkinter; from PIL import Image; print('demo dependencies ok')"
if ($LASTEXITCODE -ne 0) {
    throw "Python preview dependencies are missing. Install Pillow and use a standard Python build with tkinter."
}

& $python -X utf8 (Join-Path $PSScriptRoot "verify_submission.py")
if ($LASTEXITCODE -ne 0) {
    throw "Offline submission verification failed."
}

if ($NoLaunch) {
    Write-Host "Verification passed. Preview was not launched."
    exit 0
}

if ($FullWallpaper) {
    $pythonw = Join-Path (Split-Path -Parent $python) "pythonw.exe"
    $launcher = if (Test-Path -LiteralPath $pythonw) { $pythonw } else { $python }
    & $launcher (Join-Path $root "engine\ascii_wallpaper.pyw")
} else {
    & $python (Join-Path $root "engine\ascii_wallpaper.pyw") --preview
}

