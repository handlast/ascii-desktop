param(
    [switch]$NoStart
)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$engine = Join-Path $here 'engine'
$script = Join-Path $engine 'ascii_wallpaper.pyw'
$python = 'D:\Python\Python312\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $python = (Get-Command python.exe -ErrorAction Stop).Source
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw)) {
    throw "pythonw.exe not found next to $python"
}

& $python -m compileall -q $engine
& $python $script --startup on
if ($LASTEXITCODE -ne 0) {
    throw "Failed to enable logon startup (exit $LASTEXITCODE)"
}

if (-not $NoStart) {
    Start-Process -FilePath $pythonw -ArgumentList "`"$script`"" -WorkingDirectory $engine
}

[pscustomobject]@{
    Engine = $engine
    Python = $python
    Startup = 'enabled'
    Started = (-not $NoStart)
} | Format-List
