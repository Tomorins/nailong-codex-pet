param(
    [string]$AssetDirectory = $PSScriptRoot,
    [int]$PollMilliseconds = 90,
    [double]$EnterThreshold = 24.0,
    [double]$ExitThreshold = 32.0,
    [int]$CooldownMilliseconds = 150,
    [int]$ExitConfirmationSamples = 3,
    [switch]$Once,
    [switch]$TestSound
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$soundPath = Join-Path $AssetDirectory 'laugh.wav'
$frameDirectory = Join-Path $AssetDirectory 'laugh-frames'
$framePaths = @(Get-ChildItem -LiteralPath $frameDirectory -Filter '*.png' | Sort-Object Name | Select-Object -ExpandProperty FullName)

if (-not (Test-Path -LiteralPath $soundPath)) {
    throw "Laugh sound is missing: $soundPath"
}
if ($framePaths.Count -lt 5) {
    throw "Laugh frame templates are missing: $frameDirectory"
}

Add-Type -AssemblyName System.Drawing
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

if (-not ('NailongSound.LaughFrameMatcher' -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace NailongSound
{
    public sealed class LaughFrameMatcher : IDisposable
    {
        private readonly Bitmap[] sourceFrames;
        private byte[][] frameBytes;
        private int[][] opaqueOffsets;
        private int width;
        private int height;
        private int stride;

        public LaughFrameMatcher(string[] paths)
        {
            sourceFrames = new Bitmap[paths.Length];
            for (int i = 0; i < paths.Length; i++)
            {
                using (var loaded = new Bitmap(paths[i]))
                {
                    sourceFrames[i] = new Bitmap(loaded);
                }
            }
        }

        public double Match(int left, int top, int targetWidth, int targetHeight)
        {
            if (targetWidth < 16 || targetHeight < 16)
                return 999.0;

            EnsureTemplates(targetWidth, targetHeight);

            using (var captured = new Bitmap(targetWidth, targetHeight, PixelFormat.Format32bppArgb))
            {
                using (var graphics = Graphics.FromImage(captured))
                {
                    graphics.CopyFromScreen(left, top, 0, 0, new Size(targetWidth, targetHeight), CopyPixelOperation.SourceCopy);
                }

                int capturedStride;
                byte[] capturedBytes = ReadBytes(captured, out capturedStride);
                if (capturedStride != stride)
                    return 999.0;

                double best = double.MaxValue;
                for (int frameIndex = 0; frameIndex < frameBytes.Length; frameIndex++)
                {
                    byte[] template = frameBytes[frameIndex];
                    int[] offsets = opaqueOffsets[frameIndex];
                    long difference = 0;

                    for (int i = 0; i < offsets.Length; i++)
                    {
                        int offset = offsets[i];
                        difference += Math.Abs(capturedBytes[offset] - template[offset]);
                        difference += Math.Abs(capturedBytes[offset + 1] - template[offset + 1]);
                        difference += Math.Abs(capturedBytes[offset + 2] - template[offset + 2]);
                    }

                    if (offsets.Length > 0)
                    {
                        double meanAbsoluteError = difference / (double)(offsets.Length * 3);
                        if (meanAbsoluteError < best)
                            best = meanAbsoluteError;
                    }
                }

                return best == double.MaxValue ? 999.0 : best;
            }
        }

        private void EnsureTemplates(int targetWidth, int targetHeight)
        {
            if (frameBytes != null && width == targetWidth && height == targetHeight)
                return;

            width = targetWidth;
            height = targetHeight;
            frameBytes = new byte[sourceFrames.Length][];
            opaqueOffsets = new int[sourceFrames.Length][];

            for (int frameIndex = 0; frameIndex < sourceFrames.Length; frameIndex++)
            {
                using (var resized = new Bitmap(width, height, PixelFormat.Format32bppArgb))
                {
                    using (var graphics = Graphics.FromImage(resized))
                    {
                        graphics.CompositingMode = CompositingMode.SourceCopy;
                        graphics.CompositingQuality = CompositingQuality.HighQuality;
                        graphics.InterpolationMode = InterpolationMode.HighQualityBicubic;
                        graphics.PixelOffsetMode = PixelOffsetMode.HighQuality;
                        graphics.SmoothingMode = SmoothingMode.HighQuality;
                        graphics.DrawImage(sourceFrames[frameIndex], new Rectangle(0, 0, width, height));
                    }

                    int frameStride;
                    byte[] bytes = ReadBytes(resized, out frameStride);
                    if (frameIndex == 0)
                        stride = frameStride;

                    var offsets = new List<int>();
                    for (int y = 0; y < height; y++)
                    {
                        int row = y * frameStride;
                        for (int x = 0; x < width; x++)
                        {
                            int offset = row + x * 4;
                            if (bytes[offset + 3] >= 230)
                                offsets.Add(offset);
                        }
                    }

                    frameBytes[frameIndex] = bytes;
                    opaqueOffsets[frameIndex] = offsets.ToArray();
                }
            }
        }

        private static byte[] ReadBytes(Bitmap bitmap, out int bitmapStride)
        {
            Rectangle rectangle = new Rectangle(0, 0, bitmap.Width, bitmap.Height);
            BitmapData data = bitmap.LockBits(rectangle, ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
            try
            {
                bitmapStride = Math.Abs(data.Stride);
                byte[] bytes = new byte[bitmapStride * bitmap.Height];
                Marshal.Copy(data.Scan0, bytes, 0, bytes.Length);
                return bytes;
            }
            finally
            {
                bitmap.UnlockBits(data);
            }
        }

        public void Dispose()
        {
            foreach (Bitmap frame in sourceFrames)
                frame.Dispose();
        }
    }
}
'@
}

function Get-NailongPetElement {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $topLevel = $root.FindAll(
        [System.Windows.Automation.TreeScope]::Children,
        [System.Windows.Automation.Condition]::TrueCondition
    )
    $imageCondition = [System.Windows.Automation.PropertyCondition]::new(
        [System.Windows.Automation.AutomationElement]::ControlTypeProperty,
        [System.Windows.Automation.ControlType]::Image
    )

    foreach ($window in $topLevel) {
        try {
            $windowRect = $window.Current.BoundingRectangle
            if ($window.Current.ClassName -ne 'Chrome_WidgetWin_1' -or
                $window.Current.Name -ne 'Codex' -or
                $windowRect.Width -lt 200 -or $windowRect.Width -gt 800 -or
                $windowRect.Height -lt 200 -or $windowRect.Height -gt 800) {
                continue
            }

            $images = $window.FindAll([System.Windows.Automation.TreeScope]::Descendants, $imageCondition)
            foreach ($image in $images) {
                $className = $image.Current.ClassName
                $rect = $image.Current.BoundingRectangle
                if ($className -like 'codex-avatar-button*' -and
                    -not $image.Current.IsOffscreen -and
                    $rect.Width -ge 40 -and $rect.Height -ge 40) {
                    return $image
                }
            }
        }
        catch {
            continue
        }
    }

    return $null
}

function Test-NailongSelected {
    $userProfile = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
    $configPath = Join-Path $userProfile '.codex\config.toml'
    if (-not (Test-Path -LiteralPath $configPath)) {
        return $false
    }
    $config = Get-Content -Raw -Encoding utf8 -LiteralPath $configPath
    return $config -match '(?m)^\s*selected-avatar-id\s*=\s*["'']custom:nailong["'']\s*$'
}

$createdNew = $false
$mutex = [Threading.Mutex]::new($true, 'Local\CodexNailongLaughWatcher', [ref]$createdNew)
if (-not $createdNew) {
    $mutex.Dispose()
    exit 0
}

$player = [System.Media.SoundPlayer]::new($soundPath)
$player.Load()

if ($TestSound) {
    $player.PlaySync()
    $mutex.ReleaseMutex()
    $mutex.Dispose()
    exit 0
}

$matcher = [NailongSound.LaughFrameMatcher]::new([string[]]$framePaths)
$petElement = $null
$laughActive = $false
$lastPlayTime = [DateTime]::MinValue
$exitSampleCount = 0
$elementFailureCount = 0
$lastSelectionCheck = [DateTime]::MinValue
$nailongSelected = $false

try {
    while ($true) {
        $now = [DateTime]::UtcNow
        if (($now - $lastSelectionCheck).TotalSeconds -ge 2) {
            $nailongSelected = Test-NailongSelected
            $lastSelectionCheck = $now
        }

        if (-not $nailongSelected) {
            $petElement = $null
            if ($laughActive) {
                $player.Stop()
            }
            $laughActive = $false
            $exitSampleCount = 0
            $elementFailureCount = 0
            if ($Once) {
                Write-Output 'selected=false score=999.00 laughing=false'
                break
            }
            Start-Sleep -Milliseconds 750
            continue
        }

        if ($null -eq $petElement) {
            $petElement = Get-NailongPetElement
        }

        if ($null -eq $petElement) {
            $elementFailureCount++
            if ($laughActive -and $elementFailureCount -ge $ExitConfirmationSamples) {
                $player.Stop()
                $laughActive = $false
                $exitSampleCount = 0
            }
            if ($Once) {
                Write-Output 'selected=true pet=false score=999.00 laughing=false'
                break
            }
            Start-Sleep -Milliseconds 500
            continue
        }

        try {
            $rect = $petElement.Current.BoundingRectangle
            if ($petElement.Current.IsOffscreen -or $rect.Width -lt 16 -or $rect.Height -lt 16) {
                throw 'Pet element is not visible.'
            }

            $score = $matcher.Match(
                [int][Math]::Round($rect.Left),
                [int][Math]::Round($rect.Top),
                [int][Math]::Round($rect.Width),
                [int][Math]::Round($rect.Height)
            )
            $elementFailureCount = 0

            if ($Once) {
                Write-Output ('selected=true pet=true score={0:F2} laughing={1}' -f $score, ($score -le $EnterThreshold).ToString().ToLowerInvariant())
                break
            }

            if (-not $laughActive -and
                $score -le $EnterThreshold -and
                ($now - $lastPlayTime).TotalMilliseconds -ge $CooldownMilliseconds) {
                $player.Stop()
                $player.PlayLooping()
                $lastPlayTime = $now
                $laughActive = $true
                $exitSampleCount = 0
            }
            elseif ($laughActive) {
                if ($score -ge $ExitThreshold) {
                    $exitSampleCount++
                    if ($exitSampleCount -ge $ExitConfirmationSamples) {
                        $player.Stop()
                        $laughActive = $false
                        $exitSampleCount = 0
                    }
                }
                else {
                    $exitSampleCount = 0
                }
            }
        }
        catch {
            $petElement = $null
            $elementFailureCount++
            if ($laughActive -and $elementFailureCount -ge $ExitConfirmationSamples) {
                $player.Stop()
                $laughActive = $false
                $exitSampleCount = 0
            }
        }

        Start-Sleep -Milliseconds $PollMilliseconds
    }
}
finally {
    $player.Stop()
    $matcher.Dispose()
    $player.Dispose()
    if ($createdNew) {
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}
