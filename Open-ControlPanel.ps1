$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = 'D:\Python\Python312\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $python = (Get-Command python.exe -ErrorAction Stop).Source
}
$pythonw = Join-Path (Split-Path $python) 'pythonw.exe'
$panel = Join-Path $here 'engine\control_panel.pyw'
Start-Process -FilePath $pythonw -ArgumentList "`"$panel`"" -WorkingDirectory (Join-Path $here 'engine')
