# OnaVideoMaker Build Script v1.2.0
# Complete build with FFmpeg, ZIP, Installer, and automatic cleanup
# Usage: .\build.ps1

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "Building OnaVideoMaker v1.2.0" -ForegroundColor Cyan
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""

# 1. FFmpeg Setup
Write-Host "[FFmpeg] Verification..." -ForegroundColor Yellow
New-Item -ItemType Directory -Force bin | Out-Null

function Test-Ffmpeg {
    if (-not (Test-Path bin\ffmpeg.exe)) { return $false }
    & "$PSScriptRoot\bin\ffmpeg.exe" -version 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}

if (-not (Test-Ffmpeg)) {
    Write-Host "[FFmpeg] Missing or non-functional - downloading..." -ForegroundColor Yellow
    if (Test-Path bin\ffmpeg.exe) { Move-Item -Force bin\ffmpeg.exe bin\ffmpeg.exe.old }
    $zip = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
    $tmp = Join-Path $env:TEMP "ffmpeg-essentials"
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zip
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $exe = Get-ChildItem $tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1
    if (-not $exe) { throw "ffmpeg.exe not found in archive" }
    Copy-Item $exe.FullName bin\ffmpeg.exe -Force
    Remove-Item -Recurse -Force $tmp, $zip
    Write-Host "[FFmpeg] Downloaded and verified" -ForegroundColor Green
}

if (-not (Test-Ffmpeg)) {
    throw "FFmpeg failed. Replace bin\ffmpeg.exe with a standalone Windows version."
}

# 2. Build Environment
Write-Host "[Build] Setup environment..." -ForegroundColor Yellow
if (-not (Test-Path .buildvenv\Scripts\python.exe)) {
    Write-Host "[Build] Creating virtual environment..."
    python -m venv .buildvenv
    if ($LASTEXITCODE -ne 0) { throw "Failed to create venv" }
}

$py = Join-Path $PSScriptRoot ".buildvenv\Scripts\python.exe"
Write-Host "[Build] Installing dependencies..."
& $py -m pip install --quiet --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Failed to install dependencies" }

# 3. Handle conda DLLs if needed
$basePrefix = (& $py -c "import sys; print(sys.base_prefix)").Trim()
$ffiArgs = @()
$condaDlls = "^(ffi-?\d*|libssl-3-x64|libcrypto-3-x64|sqlite3|libbz2|liblzma|libexpat|zlib|zlib-ng2)\.dll$"
foreach ($f in (Get-ChildItem (Join-Path $basePrefix "Library\bin") -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $condaDlls })) {
    $ffiArgs += @("--add-binary", "$($f.FullName);.")
}

# 4. Clean PyInstaller cache completely
Write-Host "[PyInstaller] Cleaning old build artifacts..." -ForegroundColor Yellow
$cacheItems = @("build", "dist", "OnaVideoMaker.spec", ".pytest_cache")
foreach ($item in $cacheItems) {
    if (Test-Path $item) {
        Remove-Item -Recurse -Force $item -ErrorAction SilentlyContinue
        Write-Host "[Cleanup] Removed: $item"
    }
}

# 4. PyInstaller Build
Write-Host "[PyInstaller] Compiling..." -ForegroundColor Yellow
& $py -m PyInstaller --noconfirm --clean --windowed --name OnaVideoMaker @ffiArgs `
    --icon "assets\icon.ico" --version-file "version_info.txt" `
    --collect-all faster_whisper --collect-all ctranslate2 `
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module streamlit `
    --exclude-module matplotlib --exclude-module tkinter --exclude-module IPython `
    --add-binary "bin\ffmpeg.exe;bin" `
    --add-data "assets;assets" `
    --add-data "lol_ocr.ps1;." `
    desktop_app.py

if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
Write-Host "[PyInstaller] Build successful" -ForegroundColor Green

# 5. Create ZIP Archive
Write-Host "[Archive] Creating ZIP..." -ForegroundColor Yellow
Compress-Archive -Force -Path dist\OnaVideoMaker\* -DestinationPath dist\OnaVideoMaker-Windows.zip
Write-Host "[Archive] Created: dist\OnaVideoMaker-Windows.zip" -ForegroundColor Green

# 6. Create Installer (optional)
Write-Host "[Installer] Checking Inno Setup..." -ForegroundColor Yellow
$isccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    Write-Host "[Installer] Creating installer..."
    & $iscc installer.iss
    Write-Host "[Installer] Created: dist\OnaVideoMaker-Setup.exe" -ForegroundColor Green
} else {
    Write-Host "[Installer] Inno Setup not found (optional)" -ForegroundColor Gray
}

# 7. CLEANUP - Remove unnecessary build files
Write-Host ""
Write-Host "[Cleanup] Removing unnecessary files..." -ForegroundColor Yellow

$filesToRemove = @(
    "build",
    ".pytest_cache",
    "__pycache__",
    "*.spec",
    ".env.test",
    "build.bat"
)

foreach ($pattern in $filesToRemove) {
    if ($pattern.Contains("*")) {
        Get-ChildItem -Filter $pattern | Remove-Item -Force -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "[Cleanup] Removed: $_" }
    } else {
        if (Test-Path $pattern) {
            Write-Host "[Cleanup] Removed: $pattern"
            Remove-Item -Recurse -Force $pattern -ErrorAction SilentlyContinue
        }
    }
}

Write-Host "[Cleanup] Done" -ForegroundColor Green

# 8. Summary
Write-Host ""
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "Build Completed Successfully!" -ForegroundColor Green
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Outputs:" -ForegroundColor Cyan
Write-Host "  - Executable:  dist\OnaVideoMaker\OnaVideoMaker.exe" -ForegroundColor Gray
Write-Host "  - Portable ZIP: dist\OnaVideoMaker-Windows.zip" -ForegroundColor Gray
if ($iscc) {
    Write-Host "  - Installer:   dist\OnaVideoMaker-Setup.exe" -ForegroundColor Gray
}
Write-Host ""
Write-Host "Next:" -ForegroundColor Cyan
Write-Host "  1. Test: dist\OnaVideoMaker\OnaVideoMaker.exe" -ForegroundColor Gray
Write-Host "  2. Distribute: dist\OnaVideoMaker-Windows.zip" -ForegroundColor Gray
Write-Host "  3. Release: Push to GitHub" -ForegroundColor Gray
Write-Host ""
Write-Host "Press ENTER to close this window..."
$null = Read-Host
