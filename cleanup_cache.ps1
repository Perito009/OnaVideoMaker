# OnaVideoMaker - Cache Cleanup Script v1.0
# Nettoie complètement le cache Whisper/HuggingFace

Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "OnaVideoMaker - Nettoyage Cache v1.0.7" -ForegroundColor Cyan
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""

$ErrorActionPreference = "Continue"

# 1. Déterminer le chemin du cache HuggingFace
Write-Host "[1] Localisation du cache HuggingFace..." -ForegroundColor Yellow
$hfHome = $env:HF_HOME
if (-not $hfHome) {
    $hfHome = $env:HF_HUB_CACHE
}
if (-not $hfHome) {
    $hfHome = "$env:USERPROFILE\.cache\huggingface"
}
$cacheHubPath = if ($hfHome.EndsWith("hub")) { $hfHome } else { "$hfHome\hub" }
Write-Host "   Cache path: $cacheHubPath" -ForegroundColor Gray

# 2. Nettoyer les modèles Whisper
Write-Host ""
Write-Host "[2] Nettoyage des modèles Whisper..." -ForegroundColor Yellow
$patterns = @("models--Systran--faster-whisper-*")
$cleaned = 0

foreach ($pattern in $patterns) {
    if (Test-Path "$cacheHubPath\$pattern") {
        Get-ChildItem -Path $cacheHubPath -Filter $pattern -Directory | ForEach-Object {
            try {
                Write-Host "   Suppression: $($_.Name)" -ForegroundColor Cyan
                Remove-Item -Path $_.FullName -Recurse -Force -ErrorAction SilentlyContinue
                $cleaned++
                Write-Host "   ✓ Supprimé: $($_.Name)" -ForegroundColor Green
            } catch {
                Write-Host "   ✗ Erreur: $($_.Name) - $($_.Exception.Message)" -ForegroundColor Red
            }
        }
    }
}

if ($cleaned -eq 0) {
    Write-Host "   ℹ️  Aucun dossier modèle trouvé" -ForegroundColor Gray
} else {
    Write-Host "   ✓ Total: $cleaned dossier(s) supprimé(s)" -ForegroundColor Green
}

# 3. Nettoyer les fichiers lock/temporaires
Write-Host ""
Write-Host "[3] Nettoyage des fichiers temporaires..." -ForegroundColor Yellow
$tempPatterns = @(".lock", "*.incomplete", "*.tmp")
$tempCleaned = 0

foreach ($pattern in $tempPatterns) {
    if (Test-Path $cacheHubPath) {
        Get-ChildItem -Path $cacheHubPath -Filter $pattern -Recurse -ErrorAction SilentlyContinue | ForEach-Object {
            try {
                Remove-Item -Path $_.FullName -Force -ErrorAction SilentlyContinue
                $tempCleaned++
            } catch {}
        }
    }
}

if ($tempCleaned -gt 0) {
    Write-Host "   ✓ Supprimé $tempCleaned fichier(s) temporaire(s)" -ForegroundColor Green
} else {
    Write-Host "   ℹ️  Aucun fichier temporaire trouvé" -ForegroundColor Gray
}

# 4. Vérifier l'espace disque libéré
Write-Host ""
Write-Host "[4] Résumé du nettoyage" -ForegroundColor Yellow
if (Test-Path $cacheHubPath) {
    $remainingSize = (Get-ChildItem $cacheHubPath -Recurse | Measure-Object -Property Length -Sum).Sum / 1MB
    Write-Host "   Cache restant: $([math]::Round($remainingSize, 1)) MB" -ForegroundColor Gray
} else {
    Write-Host "   Cache restant: 0 MB" -ForegroundColor Gray
}

# 5. Vérifier l'espace disque libre
$diskInfo = Get-Volume -DriveLetter $env:SystemDrive[0]
$freeGB = $diskInfo.SizeRemaining / 1GB
Write-Host "   Espace libre: $([math]::Round($freeGB, 1)) GB" -ForegroundColor Gray

Write-Host ""
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host "✓ Nettoyage terminé!" -ForegroundColor Green
Write-Host "======================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Prochaines étapes:" -ForegroundColor Cyan
Write-Host "  1. Fermez OnaVideoMaker s'il est ouvert" -ForegroundColor Gray
Write-Host "  2. Redémarrez OnaVideoMaker" -ForegroundColor Gray
Write-Host "  3. Testez avec le modèle 'small' en premier" -ForegroundColor Gray
Write-Host "  4. Les modèles seront téléchargés automatiquement" -ForegroundColor Gray
Write-Host ""
Write-Host "Press ENTER to close..."
$null = Read-Host
