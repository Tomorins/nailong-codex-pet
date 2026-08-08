param(
    [switch]$NoAutoStart,
    [switch]$NoLaunch
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0

$packagedSourceDirectory = Join-Path $PSScriptRoot 'sound'
if (Test-Path -LiteralPath $packagedSourceDirectory) {
    $sourceDirectory = $packagedSourceDirectory
}
else {
    $projectRoot = Split-Path -Parent $PSScriptRoot
    $sourceDirectory = Join-Path $projectRoot 'output\nailong\sound'
}
$userProfile = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
$petDirectory = Join-Path $userProfile '.codex\pets\nailong'
$targetDirectory = Join-Path $petDirectory 'sound'

if (-not (Test-Path -LiteralPath (Join-Path $petDirectory 'pet.json'))) {
    throw "The installed Nailong pet was not found: $petDirectory"
}

$requiredFiles = @(
    (Join-Path $sourceDirectory 'laugh.wav'),
    (Join-Path $sourceDirectory 'watcher.ps1')
)
foreach ($file in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $file)) {
        throw "Required sound asset is missing: $file"
    }
}

$sourceFrames = @(Get-ChildItem -LiteralPath (Join-Path $sourceDirectory 'laugh-frames') -Filter '*.png' | Sort-Object Name)
if ($sourceFrames.Count -lt 5) {
    throw "Laugh frame templates are missing: $sourceDirectory\laugh-frames"
}

New-Item -ItemType Directory -Path (Join-Path $targetDirectory 'laugh-frames') -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $sourceDirectory 'laugh.wav') -Destination (Join-Path $targetDirectory 'laugh.wav') -Force
Copy-Item -LiteralPath (Join-Path $sourceDirectory 'laugh-preview.mp3') -Destination (Join-Path $targetDirectory 'laugh-preview.mp3') -Force
Copy-Item -LiteralPath (Join-Path $sourceDirectory 'watcher.ps1') -Destination (Join-Path $targetDirectory 'watcher.ps1') -Force
foreach ($frame in $sourceFrames) {
    Copy-Item -LiteralPath $frame.FullName -Destination (Join-Path (Join-Path $targetDirectory 'laugh-frames') $frame.Name) -Force
}

$watcherPath = Join-Path $targetDirectory 'watcher.ps1'
$powerShellPath = (Get-Command powershell.exe).Source
$startupShortcut = $null

if (-not $NoAutoStart) {
    $startupDirectory = [Environment]::GetFolderPath([Environment+SpecialFolder]::Startup)
    $startupShortcut = Join-Path $startupDirectory 'Nailong Codex Laugh Watcher.lnk'
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($startupShortcut)
    $shortcut.TargetPath = $powerShellPath
    $shortcut.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $watcherPath + '"'
    $shortcut.WorkingDirectory = $targetDirectory
    $shortcut.WindowStyle = 7
    $shortcut.Description = 'Play Nailong laugh audio when the Codex pet visibly enters its laugh animation.'
    $shortcut.Save()
}

if (-not $NoLaunch) {
    $arguments = @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-WindowStyle', 'Hidden',
        '-File', ('"' + $watcherPath + '"')
    )
    Start-Process -FilePath $powerShellPath -ArgumentList $arguments -WindowStyle Hidden | Out-Null
}

[pscustomobject]@{
    InstalledSoundDirectory = $targetDirectory
    StartupShortcut = $startupShortcut
    WatcherLaunched = -not $NoLaunch
}
