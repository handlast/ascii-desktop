$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $here 'engine\ascii_wallpaper.pyw'
$python = 'D:\Python\Python312\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    $python = (Get-Command python.exe -ErrorAction Stop).Source
}

& $python $script --stop
& $python $script --startup off
Write-Host 'Ascll desktop wallpaper stopped; logon startup disabled and the normal wallpaper restored.'
