# Génère dist\OnaVideoMaker\OnaVideoMaker.exe (application Windows autonome)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# FFmpeg embarqué : bin\ffmpeg.exe (copié depuis le PATH s'il est absent)
New-Item -ItemType Directory -Force bin | Out-Null
if (-not (Test-Path bin\ffmpeg.exe)) {
    $ff = Get-Command ffmpeg -ErrorAction Stop
    Copy-Item $ff.Source bin\ffmpeg.exe
}
& "$PSScriptRoot\bin\ffmpeg.exe" -version 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Le FFmpeg fourni ne démarre pas. Remplacez bin\ffmpeg.exe par une version Windows autonome avant de construire la release."
}

python -m PyInstaller --noconfirm --clean --windowed --name OnaVideoMaker `
    --collect-all faster_whisper --collect-all ctranslate2 `
    --exclude-module PyQt5 --exclude-module PyQt6 --exclude-module streamlit `
    --exclude-module matplotlib --exclude-module tkinter --exclude-module IPython `
    --add-binary "bin\ffmpeg.exe;bin" `
    --add-data "assets;assets" `
    desktop_app.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }

# Archive ZIP prête à partager
Compress-Archive -Force -Path dist\OnaVideoMaker\* -DestinationPath dist\OnaVideoMaker-Windows.zip

# Installateur .exe si Inno Setup est installé
$isccCandidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
)
$iscc = $isccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) { & $iscc installer.iss }
else { Write-Host "Inno Setup absent : installateur ignoré (le ZIP suffit)." }
