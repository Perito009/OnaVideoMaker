# 🔧 Dépannage - OnaVideoMaker

Guide de résolution des problèmes courants.

---

## 🚨 Problèmes Courants

### FFmpeg Non Trouvé

**Erreur:**
```
FFmpeg not found. Please install FFmpeg or add it to your PATH.
```

**Solution:**

**Windows (fourni):**
- Vérifiez que `bin/ffmpeg.exe` existe
- Si absent, téléchargez depuis [ffmpeg.org](https://ffmpeg.org/download.html)
- Placez dans le dossier `bin/`

Si FFmpeg échoue avec le code `3221225781` (`0xC0000135`), une bibliothèque
nécessaire est absente. L'application essaie alors la version installée dans le
`PATH`. `build.ps1` télécharge automatiquement une version Windows autonome dans
`bin/ffmpeg.exe` si elle est absente ou ne démarre pas (vérifiable avec `bin\ffmpeg.exe -version`).

**Linux:**
```bash
sudo apt-get update
sudo apt-get install ffmpeg
```

**macOS:**
```bash
brew install ffmpeg
```

---

### Clé API Invalide

**Erreur:**
```
Invalid API key: OpenAI API key is invalid or expired
```

**Solution:**
1. Vérifiez votre clé dans le fichier `.env`
2. Vérifiez qu'elle n'est pas expirée
3. Testez la clé sur le site officiel du fournisseur
4. Assurez-vous que votre compte a des crédits disponibles
5. Redémarrez l'application

**Par fournisseur:**

| Fournisseur | Lien |
|-----------|------|
| OpenAI | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) |
| Claude | [console.anthropic.com](https://console.anthropic.com) |
| Groq | [console.groq.com](https://console.groq.com) |
| Ollama | Exécute localement, pas de clé |

---

### Application Ne Démarre Pas

**Erreur:**
```
ModuleNotFoundError: No module named 'PySide6'
```

**Solution:**
```bash
# Réinstallez les dépendances
pip install -r requirements.txt

# Vérifiez Python 3.9+
python --version

# Mettez à jour pip
pip install --upgrade pip
```

---

### Prévisualisation Caméra Non Visible

**Problème:** Le bouton "👁 Prévisualiser la caméra" ne fonctionne pas

**Solution:**
1. Vérifiez que vous êtes sur la branche `main`
   ```bash
   git branch
   ```

2. Mettez à jour le code
   ```bash
   git pull origin main
   ```

3. Redémarrez l'application
   ```bash
   python desktop_app.py
   ```

4. Vérifiez les paramètres caméra (doivent être entre 0-1920)

---

### Mèmes Manquants

**Problème:** "Aucun mème trouvé dans assets/memes/"

**Solution:**

1. **Vérifiez le dossier existe:**
   ```bash
   ls -la assets/memes/
   ```

2. **Ajoutez des mèmes:**
   - Formats acceptés: PNG, GIF, JPG
   - Dimension recommandée: 400x400 pixels
   - Copiez-les dans `assets/memes/`

3. **Donnez des noms explicites:**
   - L'IA choisit d'après le nom du fichier (ex. `chat_choque.mp4`) ou `assets/memes/descriptions.json`
   - Les fichiers aux noms opaques (`stock_123.mp4`) sans description ne sont jamais utilisés
   - Plus la bibliothèque est grande, plus les clips sont variés : un mème n'est réutilisé qu'une fois tous les autres passés

---

### Problème Montage Vidéo

**Erreur:** "Video processing failed"

**Causes possibles:**

1. **Fichier vidéo corrompu**
   ```bash
   ffprobe input/video.mp4
   ```

2. **FFmpeg incompatible**
   ```bash
   ffmpeg -version
   ```

3. **Espace disque insuffisant**
   - Minimum 5GB nécessaires
   - Vidéo temporaire créée dans `work/`

**Solution:**
- Essayez avec une vidéo plus courte d'abord
- Vérifiez les logs: `work/logs/`
- Libérez de l'espace disque

---

### Horaires IA invalides ou rendu tronqué

L'application refuse un clip dont les horaires dépassent la vidéo ou un plan
de découpe qui dépasse le clip. Relancez le traitement pour obtenir une
nouvelle réponse IA. Si le message persiste, essayez un autre modèle.

Si le rendu obtenu est plus court que les découpes demandées, il est signalé
comme tronqué et ne remplace pas un clip déjà exporté. Vérifiez la vidéo
source et les messages FFmpeg avant de réessayer.

---

### Transcription Whisper Lente

**Problème:** La transcription prend trop longtemps

**Solution:**

1. **Utilisez un modèle plus rapide:**
   - Sélectionnez un modèle plus léger dans l'interface Windows.

2. **Activez CUDA** (si GPU disponible):
   ```bash
   pip install torch --index-url https://download.pytorch.org/whl/cu118
   ```

3. **Réduisez la durée** de la vidéo

---

### Modèle Whisper impossible à ouvrir

Si l'ouverture native de `model.bin` échoue, l'application réessaie de lire le
modèle par Python. Ce repli peut nécessiter davantage de mémoire. Si le
chargement échoue encore, consultez le journal pour chaque modèle et vérifiez
la connexion Internet, l'espace disque et la mémoire disponible. Le cache
Hugging Face n'est pas supprimé automatiquement.

Si Windows signale `WinError 448` (point de montage non approuvé), l'application
télécharge le modèle dans `whisper_models` du dossier de données OnaVideoMaker,
avec un cache séparé. Ce téléchargement nécessite Internet et de l'espace disque
supplémentaire ; le cache Hugging Face partagé reste intact. Redémarrez
l'application après installation d'une version comprenant ce correctif.

---

### Erreur de Mémoire

**Erreur:**
```
MemoryError: Unable to allocate memory
```

**Solution:**

1. **Réduisez la taille vidéo:**
   ```bash
   ffmpeg -i input.mp4 -s 720x480 output.mp4
   ```

2. **Augmentez la mémoire virtuelle** (Windows):
   - Paramètres → Système → Paramètres avancés du système
   - Variables d'environnement → Nouveau
   - Ajoutez `_JAVA_OPTIONS=-Xmx4G`

3. **Fermez autres applications**

---

### Logs Inaccessibles

**Problème:** Impossible de voir les logs

**Solution:**

1. **Vérifiez le dossier logs:**
   ```bash
   ls work/logs/
   ```

2. **Activez le mode debug:**
   - Dans `.env`: `LOG_LEVEL=DEBUG`
   - Redémarrez l'application

3. **Logs en direct:**
   ```bash
   tail -f work/logs/app.log
   ```

---

## 🆘 Problèmes Avancés

### Conflit Merge Git

```bash
git status
# Voir les fichiers en conflit
nano fichier_conflictuel.py
# Résoudre manuellement
git add fichier_conflictuel.py
git commit -m "fix: résoudre conflit merge"
```

### Réinitialiser Complètement

```bash
# Restaurer état initial
git reset --hard HEAD
git clean -fd

# Réinstaller tout
rm -rf venv
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Performance GPU

Verifiez si CUDA est utilisé:
```python
import torch
print(torch.cuda.is_available())
print(torch.cuda.get_device_name(0))
```

---

## 📞 Besoin d'Aide Supplémentaire?

- 🐛 **Bug confirmé**: [Ouvrir une issue](https://github.com/Perito009/OnaVideoMaker/issues)
- 💡 **Question**: [Discussion](https://github.com/Perito009/OnaVideoMaker/discussions)
- 💬 **Chat en direct**: [Discord](https://discord.gg/...)

---

<div align="center">

**Problème non listé? [Créez une issue](https://github.com/Perito009/OnaVideoMaker/issues) avec:**
- Description du problème
- Logs de `work/logs/app.log`
- Votre configuration (Python version, OS, etc.)

</div>
