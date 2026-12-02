# 🏆 Bonnes Pratiques - OnaVideoMaker

Guide des meilleures pratiques pour utiliser OnaVideoMaker efficacement.

---

## 🎬 Préparation Vidéo

### Format Optimal
- **Résolution**: 1920x1080 (Full HD) minimum
- **Codec**: H.264 (MP4)
- **Taux images**: 30 fps ou 60 fps
- **Durée**: 30 min à 3h (optimal: 1-2h)

### Exemple Conversion
```bash
ffmpeg -i input.webm -c:v libx264 -crf 23 -c:a aac -q:a 100 output.mp4
```

---

## 🤖 Optimisation LLM

### Choix du Modèle

| Modèle | Vitesse | Coût | Qualité | Cas d'Usage |
|--------|---------|------|---------|------------|
| GPT-4o | Rapide | Élevé | Excellente | Clips professionnels |
| Claude 3.5 | Moyen | Moyen | Très bonne | Équilibré |
| Groq | ⚡ Très rapide | Bas | Bonne | Prototypage |
| Ollama | Très rapide | 0€ | Moyenne | Développement |

### Prompts Efficaces
```python
# Bon
"Extrait les 5 moments les plus viraux de cette transcription..."

# Moins bon
"Fais du montage de ce contenu"
```

---

## 📸 Configuration Caméra

### Best Practices XY

| Cas | Largeur | Hauteur | X | Y |
|-----|---------|---------|---|---|
| Cointra sup-gauche | 400 | 300 | 20 | 20 |
| Corniche sup-droit | 400 | 300 | 1500 | 20 |
| Plein écran | 1920 | 1080 | 0 | 0 |
| Miniature | 320 | 240 | 1600 | 850 |

### Checklist Prévisualisation
- [ ] Caméra bien centrée
- [ ] Pas de cut de visage
- [ ] Arrière-plan visible
- [ ] Contraste suffisant

---

## 🎨 Mèmes et Assets

### Organisation
```
assets/
├── memes/
│   ├── gaming/
│   ├── reaction/
│   ├── text/
│   └── trending/
└── sfx/
    ├── transitions/
    ├── reactions/
    └── ambient/
```

### Formats Mèmes
- **Format**: PNG > GIF > JPG
- **Résolution**: 400x400 (carré)
- **Transparence**: PNG avec alpha

### Bruitages
- **Format**: MP3 ou WAV
- **Durée**: 1-3 secondes (transitions)
- **Volume**: -20dB (ne pas dominer)

---

## ⚙️ Configuration Production

### Variables d'Environnement
```bash
# .env.production
DEBUG=false
LOG_LEVEL=INFO
GIPHY_API_KEY=your_key
OPENAI_API_KEY=your_key

# Optionnel
OUTPUT_DIR=/path/to/large/disk
CACHE_DIR=/path/to/fast/disk
```

### Performance
```bash
# Installer avec optimisations
pip install -r requirements.txt --compile
pip install torch --index-url https://download.pytorch.org/whl/cu118
```

---

## 🚀 Workflow Optimal

### 1️⃣ Préparation
```bash
# Vérifier fichier vidéo
ffprobe -v error -show_entries format=duration input.mp4

# Vérifier clés API
grep -v '^#' .env | grep API
```

### 2️⃣ Lancement
```bash
python desktop_app.py
```

### 3️⃣ Configuration
- Sélectionnez provider (Groq = rapide, GPT-4o = qualité)
- Configurez caméra avec prévisualisation
- Testez avec vidéo courte d'abord

### 4️⃣ Production
- Lancez sur vidéo complète
- Monitorez les logs
- Réajustez si nécessaire

---

## 🔍 Monitoring et Logs

### Logs Utiles
```bash
# Afficher logs en temps réel
tail -f work/logs/app.log

# Chercher erreurs
grep ERROR work/logs/app.log

# Statut agents
grep "Agent" work/logs/app.log
```

### Métriques Clés
- Temps transcription: < 10 min pour 1h vidéo
- Temps montage: < 5 min
- Espace disque utilisé: ~2x taille vidéo

---

## 💡 Tips & Tricks

### Accélérer Traitement
1. Réduisez résolution: 1280x720
2. Utilisez Groq (très rapide)
3. Modèle Whisper "base"
4. GPU CUDA si disponible

### Meilleure Qualité
1. GPT-4o + Claude = meilleure détection
2. Résolution 1920x1080
3. Modèle Whisper "small"
4. Mèmes haute résolution

### Économiser Coûts
1. Utilisez Groq (95% moins cher)
2. Ollama (gratuit)
3. Batch traitement
4. Cache résultats

---

## ⚠️ Erreurs à Éviter

| Erreur | Effet | Solution |
|--------|-------|----------|
| Vidéo > 3h | Crash mémoire | Divisez vidéo |
| Clé API expirée | Erreur API | Renouvelez clé |
| Espace disque < 1GB | Crash | Libérez espace |
| Mèmes introuvables | Pas de mèmes | Vérifiez chemin |
| FFmpeg absent | Erreur montage | Installez FFmpeg |

---

## 🎓 Tutoriels Vidéo

Consultez nos guides:
- [GUIDE_CAMERA_PREVIEW.md](../GUIDE_CAMERA_PREVIEW.md) — Prévisualisation
- [README.md](../README.md) — Démarrage rapide
- [CONTRIBUTING.md](../CONTRIBUTING.md) — Pour développeurs

---

<div align="center">

**Besoin d'aide? Consultez [Dépannage](./TROUBLESHOOTING.md)**

</div>
