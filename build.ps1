# OnaVideoMaker Windows build
param(
    [string]$OutputDirectory = "dist",
    [string]$Python = ""
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Building OnaVideoMaker v1.5.0"

if (-not $Python) {
    $buildPython = Join-Path $PSScriptRoot ".buildvenv\Scripts\python.exe"
    $Python = if (Test-Path -LiteralPath $buildPython) { $buildPython } else { "python" }
}

if ([System.IO.Path]::IsPathRooted($OutputDirectory)) {
    $output = [System.IO.Path]::GetFullPath($OutputDirectory)
} else {
    $output = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot $OutputDirectory))
}
$appDir = Join-Path $output "OnaVideoMaker"
$workDir = Join-Path $output "work"
$archive = Join-Path $output "OnaVideoMaker-Windows.zip"
$installer = Join-Path $output "OnaVideoMaker-Setup.exe"
foreach ($path in @($appDir, $workDir, $archive, $installer)) {
    if (Test-Path -LiteralPath $path) {
        throw "Build output already exists: $path. Choose a new -OutputDirectory; existing files are not deleted."
    }
}

$isccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 is required to build the installer."
}

$ffmpeg = Join-Path $PSScriptRoot "bin\ffmpeg.exe"
if (-not (Test-Path -LiteralPath $ffmpeg)) {
    $systemFfmpeg = Get-Command ffmpeg.exe -ErrorAction SilentlyContinue
    if (-not $systemFfmpeg) { throw "FFmpeg is missing; install it or place ffmpeg.exe in bin." }
    $ffmpeg = $systemFfmpeg.Source
}
& $ffmpeg -version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { throw "FFmpeg cannot start: $ffmpeg" }

& $Python -m PyInstaller --version
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is unavailable in the selected Python environment."
}
& $Python -c "from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink"
if ($LASTEXITCODE -ne 0) {
    throw "Qt Multimedia is unavailable in the selected Python environment. Install the locked build dependencies."
}

New-Item -ItemType Directory -Force -Path $output, $workDir | Out-Null

$basePrefix = (& $Python -c "import sys; print(sys.base_prefix)").Trim()
if ($LASTEXITCODE -ne 0) { throw "Cannot inspect the selected Python environment." }
$icon = Join-Path $PSScriptRoot "assets\icon.ico"
$faceModel = Join-Path $PSScriptRoot "assets\models\face_detection_yunet_2023mar.onnx"
$ocrScript = Join-Path $PSScriptRoot "lol_ocr.ps1"
$tutorialVideo = Join-Path $PSScriptRoot "docs\video\OnaVideoMaker-Tutoriel-FR.mp4"
if (-not (Test-Path -LiteralPath $tutorialVideo -PathType Leaf)) { throw "Tutorial video is missing: $tutorialVideo" }
$versionFile = Join-Path $PSScriptRoot "version_info.txt"
$entryPoint = Join-Path $PSScriptRoot "desktop_app.py"
$ffiArgs = @()
$condaDlls = "^(ffi-?\d*|libssl-3-x64|libcrypto-3-x64|libmpdec-4|sqlite3|libbz2|liblzma|libexpat|zlib|zlib-ng2)\.dll$"
foreach ($f in (Get-ChildItem (Join-Path $basePrefix "Library\bin") -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $condaDlls })) {
    $ffiArgs += @("--add-binary", "$($f.FullName);.")
}

& $Python -m PyInstaller --noconfirm --windowed --name OnaVideoMaker @ffiArgs `
    --distpath $output --workpath $workDir --specpath $workDir `
    --icon $icon --version-file $versionFile `
    --collect-all faster_whisper --collect-all ctranslate2 `
    --hidden-import PySide6.QtMultimedia `
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module streamlit `
    --exclude-module matplotlib --exclude-module tkinter --exclude-module IPython `
    --add-binary "$ffmpeg;bin" `
    --add-data "$icon;assets" `
    --add-data "$faceModel;assets\models" `
    --add-data "$ocrScript;." `
    --add-data "$tutorialVideo;docs\video" `
    $entryPoint
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed (exit code $LASTEXITCODE)." }
if (-not (Test-Path -LiteralPath (Join-Path $appDir "OnaVideoMaker.exe"))) {
    throw "PyInstaller did not produce the application executable."
}

$multimediaFiles = @(
    "_internal\PySide6\QtMultimedia.pyd",
    "_internal\PySide6\Qt6Multimedia.dll",
    "_internal\PySide6\plugins\multimedia\ffmpegmediaplugin.dll"
)
foreach ($relative in $multimediaFiles) {
    if (-not (Test-Path -LiteralPath (Join-Path $appDir $relative) -PathType Leaf)) {
        throw "Required Qt Multimedia component is missing from the package: $relative"
    }
}

$assetRoot = Join-Path $appDir "_internal\assets"
if (-not (Test-Path -LiteralPath (Join-Path $appDir "_internal\docs\video\OnaVideoMaker-Tutoriel-FR.mp4") -PathType Leaf)) {
    throw "Packaged tutorial video is missing."
}
if (-not (Test-Path -LiteralPath $assetRoot)) { throw "Packaged assets directory is missing." }
$allowedAssets = @("icon.ico", "models\face_detection_yunet_2023mar.onnx")
$prefix = $assetRoot.TrimEnd('\') + '\'
foreach ($file in Get-ChildItem -LiteralPath $assetRoot -Recurse -File) {
    $relative = $file.FullName.Substring($prefix.Length)
    if ($relative -notin $allowedAssets) { throw "Unexpected packaged asset: $relative" }
}
foreach ($relative in $allowedAssets) {
    if (-not (Test-Path -LiteralPath (Join-Path $assetRoot $relative))) {
        throw "Required packaged asset is missing: $relative"
    }
}

Copy-Item -LiteralPath (Join-Path $PSScriptRoot "THIRD_PARTY_NOTICES.md") -Destination $appDir
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "LICENSE") -Destination $appDir
for ($attempt = 1; $attempt -le 6; $attempt++) {
    Remove-Item -LiteralPath $archive -ErrorAction SilentlyContinue
    try {
        Compress-Archive -Path (Join-Path $appDir "*") -DestinationPath $archive -ErrorAction Stop
        break
    } catch {
        # Un antivirus peut verrouiller brièvement les fichiers fraîchement générés
        if ($attempt -eq 6) { throw }
        Start-Sleep -Seconds 10
    }
}

& $iscc "/O$output" "/DAppSource=$appDir" installer.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed (exit code $LASTEXITCODE)." }
if (-not (Test-Path -LiteralPath $installer)) { throw "Installer was not created: $installer" }

Write-Host "Build complete:"
Write-Host "  Application: $appDir"
Write-Host "  ZIP: $archive"
Write-Host "  Installer: $installer"
Write-Host "  Build intermediates: $workDir"
