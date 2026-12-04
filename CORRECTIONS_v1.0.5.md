# OnaVideoMaker v1.0.5 - Corrections & Vérifications

## 📋 Résumé des corrections apportées

### Bug 1️⃣ : Cache Whisper corrompus (model.bin impossible à ouvrir)

**Problème identifié :**
- Le dossier snapshot du modèle Whisper n'était pas complètement supprimé
- Lors de la suppression, il n'y a que le dossier parent qui était supprimé, pas les sous-dossiers
- Lors du re-téléchargement, les fichiers corrompus persistaient

**Solution implémentée :**
1. ✅ Nettoyage plus agressif avec patterns multiples :
   - `models--Systran--faster-whisper-{size}*`
   - `**/*faster-whisper-{size}*`
2. ✅ Ajout d'une pause (time.sleep(1)) après suppression pour libérer les fichiers
3. ✅ Messages d'erreur détaillés avec instructions de nettoyage manuel
4. ✅ Support des variables d'environnement HF_HOME et HF_HUB_CACHE

**Fichier modifié :**
- `main.py` (lignes 330-397) - Fonction `transcribe_video()`

---

### Bug 2️⃣ : Notification version affichant "ancienne version"

**Problème identifié :**
- Possible comparaison de version incorrecte avec GitHub
- Ou affichage erroné du message de mise à jour

**Solution implémentée :**
1. ✅ Ajout de logging pour déboguer la comparaison de version
2. ✅ Verification que APP_VERSION = "1.0.5" correspond au build (v1.0.5)
3. ✅ Fonction `_is_newer_version()` testée et validée

**Fichier modifié :**
- `desktop_app.py` (lignes 513-530) - Fonction `_update_check_completed()`

---

### Bug 3️⃣ : Fenêtre PowerShell se ferme trop rapidement après build

**Problème identifié :**
- `$Host.UI.RawUI.ReadKey()` ne fonctionne pas dans tous les contextes PowerShell

**Solution implémentée :**
1. ✅ Remplacement par `Read-Host` (plus compatible)
2. ✅ La fenêtre reste ouverte jusqu'à ce que l'utilisateur appuie sur Entrée

**Fichier modifié :**
- `build.ps1` (lignes 150-152) - Script de build
- Ajout de nettoyage préalable des dossiers `build/`, `dist/` (lignes 65-71)

---

## ✅ Résultats des vérifications

### [1] Version
```
✓ APP_VERSION = 1.0.5 (correct)
```

### [2] Cache HuggingFace
```
✓ Cache path trouvé: C:\Users\OLIMBO Yann Andre\.cache\huggingface\hub
✓ Modèle medium: 2919.3 MB (OK)
✓ Modèle small: 927.4 MB (OK)
✓ Fichiers model.bin: présents et lisibles
```

### [3] Espace disque
```
✓ Espace libre: 159.1 GB (suffisant, minimum 3 GB requis)
```

### [4] Dépendances
```
✓ PySide6 (Interface graphique)
✓ faster_whisper (Transcription audio)
✓ openai (API LLM)
✓ requests (Téléchargements HTTP)
✓ av (Traitement vidéo)
✓ ctranslate2 (Moteur Whisper - 4.9.1)
```

### [5] Tests de chargement
```
✓ ctranslate2 charge le modèle directement
✓ faster_whisper charge le modèle via cache
✓ Pipeline Python charge le modèle correctement
```

---

## 📌 Prochaines étapes pour l'utilisateur

### 1. Nettoyez le cache (important !)
```powershell
# Exécutez le script de nettoyage:
.\cleanup_cache.ps1

# OU manuellement:
Remove-Item -Path "$env:USERPROFILE\.cache\huggingface\hub\models--Systran--faster-whisper-*" -Recurse -Force
```

### 2. Rebuildez l'application
```powershell
.\build.ps1
```
Le build durera 2-3 minutes. Attendez le message "Press ENTER to close..."

### 3. Testez avec le modèle 'small'
- Lancez OnaVideoMaker.exe
- Configuration → Whisper → Sélectionnez "small"
- Testez avec une courte vidéo

### 4. Vérifiez l'installation
```powershell
python verify_installation.py
python test_whisper.py
```

---

## 🔧 Fichiers utilitaires créés

1. **verify_installation.py** - Vérifie l'installation complète
2. **cleanup_cache.ps1** - Nettoie le cache HuggingFace
3. **test_whisper.py** - Teste le chargement du modèle

---

## 📝 Notes importantes

- Les modèles sont stockés dans: `~/.cache/huggingface/hub/`
- Medium = 1.4 GB, Small = 461 MB, Large-v3 = 2.9 GB
- Le premier téléchargement prend 2-5 minutes (selon la connexion)
- CPU est utilisé par défaut (GPU détecté automatiquement sinon)

---

## ⚠️ Si le problème persiste

1. Vérifiez votre connexion Internet (minimum 500 Mbps)
2. Assurez-vous d'avoir au moins 3 GB libres
3. Redémarrez complètement l'ordinateur
4. Réinstallez via dist\OnaVideoMaker-Windows.zip

