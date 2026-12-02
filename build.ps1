# Génère dist\OnaVideoMaker\OnaVideoMaker.exe (application Windows autonome)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# FFmpeg embarqué : bin\ffmpeg.exe doit être une version Windows autonome (sans DLL externes).
# Absent ou non fonctionnel, il est téléchargé automatiquement (build statique gyan.dev).
New-Item -ItemType Directory -Force bin | Out-Null
function Test-Ffmpeg {
    if (-not (Test-Path bin\ffmpeg.exe)) { return $false }
    & "$PSScriptRoot\bin\ffmpeg.exe" -version 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}
if (-not (Test-Ffmpeg)) {
    Write-Host "FFmpeg absent ou non fonctionnel : téléchargement d'une version autonome…"
    if (Test-Path bin\ffmpeg.exe) { Move-Item -Force bin\ffmpeg.exe bin\ffmpeg.exe.old }
    $zip = Join-Path $env:TEMP "ffmpeg-release-essentials.zip"
    $tmp = Join-Path $env:TEMP "ffmpeg-essentials"
    $ProgressPreference = "SilentlyContinue"
    Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zip
    if (Test-Path $tmp) { Remove-Item -Recurse -Force $tmp }
    Expand-Archive -Path $zip -DestinationPath $tmp -Force
    $exe = Get-ChildItem $tmp -Recurse -Filter ffmpeg.exe | Select-Object -First 1
    if (-not $exe) { throw "ffmpeg.exe introuvable dans l'archive téléchargée." }
    Copy-Item $exe.FullName bin\ffmpeg.exe -Force
    Remove-Item -Recurse -Force $tmp, $zip
}
if (-not (Test-Ffmpeg)) {
    throw "Le FFmpeg fourni ne démarre pas. Remplacez bin\ffmpeg.exe par une version Windows autonome avant de construire la release."
}

# Environnement de build isolé (PySide6 pip, comme sur la CI) : évite d'embarquer l'environnement conda
# et les DLL Qt hors package qui rendent l'exécutable inutilisable.
if (-not (Test-Path .buildvenv\Scripts\python.exe)) {
    python -m venv .buildvenv
    if ($LASTEXITCODE -ne 0) { throw "Création de l'environnement de build impossible" }
}
$py = Join-Path $PSScriptRoot ".buildvenv\Scripts\python.exe"
& $py -m pip install --quiet --disable-pip-version-check -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "Installation des dépendances impossible" }

# Python conda : les DLL des modules standard (_ctypes, _ssl, _sqlite3, _bz2, _lzma, pyexpat, zlib)
# sont hors du dossier DLLs et ne sont pas embarquées automatiquement.
$basePrefix = (& $py -c "import sys; print(sys.base_prefix)").Trim()
$ffiArgs = @()
$condaDlls = "^(ffi-?\d*|libssl-3-x64|libcrypto-3-x64|sqlite3|libbz2|liblzma|libexpat|zlib|zlib-ng2)\.dll$"
foreach ($f in (Get-ChildItem (Join-Path $basePrefix "Library\bin") -File -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $condaDlls })) {
    $ffiArgs += @("--add-binary", "$($f.FullName);.")
}

& $py -m PyInstaller --noconfirm --clean --windowed --name OnaVideoMaker @ffiArgs `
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
