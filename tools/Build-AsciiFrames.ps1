param(
    [string]$GifPath = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\ascii.gif')),
    [string]$OutputPath = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\engine\data\ascll-frames.json'))
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

if (-not (Test-Path -LiteralPath $GifPath)) {
    throw "GIF not found: $GifPath"
}

$scale = 3
$frameMs = 150
$sourceHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $GifPath).Hash.ToLowerInvariant()
$image = [System.Drawing.Image]::FromFile($GifPath)
$frames = [System.Collections.Generic.List[string]]::new()

try {
    $dimension = [System.Drawing.Imaging.FrameDimension]::new($image.FrameDimensionsList[0])
    $frameCount = $image.GetFrameCount($dimension)
    $random = [System.Random]::new(0x4153434C)

    for ($frameIndex = 0; $frameIndex -lt $frameCount; $frameIndex++) {
        [void]$image.SelectActiveFrame($dimension, $frameIndex)
        $bitmap = [System.Drawing.Bitmap]::new(
            $image.Width,
            $image.Height,
            [System.Drawing.Imaging.PixelFormat]::Format32bppArgb
        )
        try {
            $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
            try {
                $graphics.Clear([System.Drawing.Color]::White)
                $graphics.DrawImage($image, 0, 0, $image.Width, $image.Height)
            } finally {
                $graphics.Dispose()
            }

            $rect = [System.Drawing.Rectangle]::new(0, 0, $bitmap.Width, $bitmap.Height)
            $locked = $bitmap.LockBits(
                $rect,
                [System.Drawing.Imaging.ImageLockMode]::ReadOnly,
                [System.Drawing.Imaging.PixelFormat]::Format32bppArgb
            )
            try {
                $bytes = [byte[]]::new([Math]::Abs($locked.Stride) * $bitmap.Height)
                [System.Runtime.InteropServices.Marshal]::Copy(
                    $locked.Scan0,
                    $bytes,
                    0,
                    $bytes.Length
                )

                $text = [System.Text.StringBuilder]::new(
                    [int][Math]::Ceiling($bitmap.Width / $scale) + 1
                )
                for ($y = 0; $y -lt $bitmap.Height; $y += $scale) {
                    for ($x = 0; $x -lt $bitmap.Width; $x += $scale) {
                        $offset = ($y * $locked.Stride) + ($x * 4)
                        $average = (
                            [int]$bytes[$offset] +
                            [int]$bytes[$offset + 1] +
                            [int]$bytes[$offset + 2]
                        ) / 3.0

                        if ($average -gt 253) {
                            [void]$text.Append(' ')
                            continue
                        }

                        $level = [Math]::Floor($average / 255 * 2)
                        switch ($level) {
                            0 { [void]$text.Append($(if ($random.Next(2) -eq 0) { '0' } else { '1' })) }
                            1 { [void]$text.Append('.') }
                            default { [void]$text.Append(' ') }
                        }
                    }
                    [void]$text.Append("`n")
                }
                $frames.Add($text.ToString())
            } finally {
                $bitmap.UnlockBits($locked)
            }
        } finally {
            $bitmap.Dispose()
        }
    }

    $result = [ordered]@{
        source = [IO.Path]::GetFileName($GifPath)
        source_sha256 = $sourceHash
        source_width = $image.Width
        source_height = $image.Height
        scale = $scale
        frame_ms = $frameMs
        frame_count = $frameCount
        frames = $frames.ToArray()
    }
    $json = $result | ConvertTo-Json -Depth 4 -Compress
    $outputDirectory = Split-Path -Parent $OutputPath
    New-Item -ItemType Directory -Force -Path $outputDirectory | Out-Null
    [IO.File]::WriteAllText(
        $OutputPath,
        $json + [Environment]::NewLine,
        [Text.UTF8Encoding]::new($false)
    )

    [pscustomobject]@{
        Source = $GifPath
        SourceSha256 = $sourceHash
        FrameCount = $frameCount
        FrameWidth = [int][Math]::Ceiling($image.Width / $scale)
        FrameHeight = [int][Math]::Ceiling($image.Height / $scale)
        Output = $OutputPath
        Bytes = (Get-Item -LiteralPath $OutputPath).Length
    } | Format-List
} finally {
    $image.Dispose()
}
