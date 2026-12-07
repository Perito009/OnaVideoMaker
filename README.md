# 🎬 OnaVideoMaker — Studio IA Twitch

**Studio de clipping automatisé avec IA pour Twitch** | Analyse VOD & Chat | Détection de moments viraux | Montage 9:16 avec zooms, mèmes et sous-titres

![OnaVideoMaker](https://img.shields.io/badge/Python-3.9+-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)
Lien de telechargement windows : [Télécharger](https://github.com/Perito009/OnaVideoMaker/releases)
---

## ✨ Fonctionnalités Principales

### 🤖 **Multi-Agents IA**
- **Agent 1** : Analyse VOD & Chat Twitch, détecte moments viraux
- **Agent 2** : Génération de mèmes (locaux ou web via Giphy)
- **Agent 3** : Montage automatisé avec zooms, transitions et sous-titres

### 🎥 **Format Short-Form Ready**
- Conversion 9:16 optimisée pour TikTok, Instagram Reels, YouTube Shorts
- Zoom dynamique sur les moments clés
- Prévisualisation caméra en temps réel avec ajustement XY en direct
- Mode Gaming : disposition webcam et jeu existante. Dans l'aperçu, fais glisser
  le cadre vert de la webcam et clique sur « Enregistrer » pour utiliser et mémoriser le
  cadrage manuel ; la détection automatique est alors désactivée.
- Mode Montage normal : recadrage central de la vidéo en 9:16, sans détection
  ni panneau webcam. Les réglages gaming restent mémorisés.

En mode Gaming, l'IA utilise les paroles et le chat. Pour League of Legends,
deux sources locales facultatives peuvent également signaler les kills :

- **Suivi en direct** : pendant la partie, clique sur « Démarrer le suivi LoL »
  et choisis un fichier JSON. Arrête le suivi avant de fermer le jeu ; le
  fichier est mis à jour pendant la partie. Les événements indiquent les kills
  de tous les joueurs et le nombre d'assistances, sans conserver leurs noms.
  La vidéo doit être enregistrée séparément.
- **VOD seule** : active « Détection visuelle expérimentale ». Windows OCR
  analyse localement les annonces de kill en français ou en anglais ; un pack
  de langue OCR correspondant doit être installé. Les annonces masquées,
  illisibles ou trop brèves peuvent être manquées, et des faux positifs sont
  possibles. La détection visuelle ne reconnaît pas les assistances.

Pour synchroniser le suivi avec une VOD du même match, sélectionne le JSON et
indique l'horloge de la partie au début de la vidéo, en secondes (3:58 = 238).
Lors d'un replay, une avance dans la timeline peut sauter des événements et un
retour en arrière interrompt le suivi ; lire le replay sans saut. Une VOD sans
fichier d'événements ne bénéficie que des paroles, du chat et, si elle est
activée, de la détection visuelle expérimentale.

Les extraits d'événements conservent jusqu'à 75 secondes avant le premier kill
détecté et incluent les kills regroupés, sans coupe, dans la limite de trois
minutes. Les extraits qui se chevauchent sont regroupés ; si leur durée dépasse
trois minutes, ils sont séparés sans doublon et une partie du contexte peut se
trouver dans l'extrait précédent. Un kill ne donne pas le début exact du combat : une minute avant ce
début ne peut donc pas être garantie. Si la vidéo est trop courte, seul le
contexte disponible est conservé. Pour les actions dont le début est identifié
par l'IA, une minute précédente est préservée si elle existe.

### 🎨 **Montage Professionnel**
- Sous-titrage automatique via Whisper
- Insertion de mèmes personnalisés
- Bruitages et musique de fond
- Plusieurs modèles de sortie

Les mèmes vidéo et GIF sont animés et répétés pendant leur durée prévue ; les
images restent affichées pendant toute la durée de l'overlay. Les sous-titres,
zooms et overlays suivent les coupes, et les transitions demandées sont des
fondus au noir et audio qui ne raccourcissent pas le clip.

### 🔗 **Intégrations LLM**
- OpenAI (GPT-4, GPT-4o)
- Groq
- Mistral AI
- Google Gemini
- DeepSeek

---

## 🚀 Installation Rapide

### Prérequis
- **Python 3.9+**
- **FFmpeg** (fourni pour Windows, à installer manuellement sur Linux/macOS)
- **Git**

### Étapes

1. **Clonez le dépôt**
   ```bash
   git clone https://github.com/YourUsername/OnaVideoMaker.git
   cd OnaVideoMaker
   ```

2. **Créez un environnement virtuel**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Linux/macOS
   source venv/bin/activate
   ```

3. **Installez les dépendances**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configuration initiale**
   ```bash
   # Créez un fichier .env pour vos clés API
   copy .env.example .env
   # Ou sur Linux/macOS: cp .env.example .env
   ```

5. **Lancez l'application**
   ```bash
   python desktop_app.py
   ```

---

## 📋 Configuration

### Fichier `.env`
```env
# LLM Providers
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
GROQ_API_KEY=gsk_...
MISTRAL_API_KEY=...

# Giphy (Optionnel — pour les mèmes web)
GIPHY_API_KEY=dc...

# Paramètres optionnels
OLLAMA_BASE_URL=http://localhost:11434
```

### Paramètres Caméra
Configurables dans l'interface gauche:
- **Largeur** : 0-1920px (défaut: 360)
- **Hauteur** : 0-1080px (défaut: 270)
- **Position X** : 0-1920px (défaut: 1540)
- **Position Y** : 0-1080px (défaut: 20)

💡 Utilisez le bouton **"👁 Prévisualiser la caméra"** pour ajuster en temps réel!

---

## 🎮 Utilisation

### Interface Principale

1. **Choisissez votre fournisseur LLM** (OpenAI, Groq, Mistral AI, Google Gemini ou DeepSeek)
2. **Entrez vos clés API** (sécurisées, non enregistrées)
3. **Sélectionnez votre modèle** et options de montage
4. **Téléchargez votre VOD** ou collez une URL Twitch
5. **Lancez l'analyse** et laissez les agents travailler
6. **Téléchargez** votre clip monté

### Mode Desktop (GUI)
```bash
python desktop_app.py
```

### Mode CLI
```bash
python main.py --vod input/twitch_vod.mp4 --output output/clip.mp4
```

---

## 📁 Structure du Projet

```
OnaVideoMaker/
├── desktop_app.py            # Interface Windows (PySide6)
├── main.py                   # Pipeline d'analyse et montage
├── llm_providers.py          # Gestion des providers LLM
├── requirements.txt          # Dépendances Python
├── GUIDE_CAMERA_PREVIEW.md   # Guide détaillé caméra
├── CHANGELOG_v1.0.4.md       # Historique des versions
├── .env.example              # Template .env
├── assets/
│   ├── memes/               # Mèmes locaux (PNG/GIF)
│   └── sfx/                 # Bruitages et musique
├── input/                   # Fichiers d'entrée (VOD, etc.)
├── output/                  # Clips montés générés
├── docs/                    # Documentation additionnelle
└── tests/                   # Tests unitaires
```

---

## 🔧 Guides Avancés

### 📸 Prévisualisation Caméra
Voir [GUIDE_CAMERA_PREVIEW.md](./GUIDE_CAMERA_PREVIEW.md) pour :
- Configuration des paramètres XY en direct
- Aperçu interactif en temps réel
- Optimisation du cadrage

### 🎬 Montage Personnalisé
Modifiez `main.py` pour :
- Ajouter des filtres vidéo personnalisés
- Intégrer vos propres templates
- Régler la durée des clips et transitions

### 🤖 Agents Personnalisés
Éditez `llm_providers.py` pour :
- Ajouter de nouveaux fournisseurs LLM
- Modifier les prompts des agents
- Régler les paramètres de génération

---

## 📊 Logs et Débogage

Les logs sont enregistrés dans le dossier `work/`:
```bash
work/
├── logs/                    # Logs d'exécution
├── temp/                    # Fichiers temporaires
└── cache/                   # Cache des analyses
```

Activez le mode debug dans l'interface pour plus de détails.

---

## 🐛 Dépannage

### FFmpeg non trouvé
```bash
# Windows (fourni)
# Vérifiez que bin/ffmpeg.exe existe

# Linux
sudo apt-get install ffmpeg

# macOS
brew install ffmpeg
```

### Erreur API LLM
- Vérifiez votre clé API dans le `.env`
- Testez la connexion réseau
- Consultez les logs dans le dossier `work/`

### Problème de mèmes
- Assurez-vous que `assets/memes/` contient des fichiers PNG/GIF
- Vérifiez votre clé Giphy pour les mèmes web
- Utilisez le bouton "Réactualiser les mèmes" dans l'interface

---

## 🤝 Contribution

Les contributions sont bienvenues! Pour contribuer:

1. **Forkez** le dépôt
2. **Créez une branche** (`git checkout -b feature/NomFonctionnalité`)
3. **Committez** vos changements (`git commit -m 'Ajout: Description'`)
4. **Poussez** vers la branche (`git push origin feature/NomFonctionnalité`)
5. **Ouvrez une Pull Request**

Consultez [CONTRIBUTING.md](./docs/CONTRIBUTING.md) pour les normes de code.

---

## 📝 Changelog

Voir [CHANGELOG_v1.0.4.md](./CHANGELOG_v1.0.4.md) pour l'historique complet.

**Dernières mises à jour v1.0.4:**
- ✨ Prévisualisation caméra en temps réel
- 🎯 Amélioration détection moments viraux
- 🐛 Corrections de bugs montage

---

## 📄 License

Ce projet est licencié sous la licence [MIT](./LICENSE).

---

## 💬 Support

- 📧 **Email**: support@onavideomaker.dev
- 🐛 **Issues**: [GitHub Issues](https://github.com/YourUsername/OnaVideoMaker/issues)
- 💡 **Discussions**: [GitHub Discussions](https://github.com/YourUsername/OnaVideoMaker/discussions)
- 🎮 **Discord**: [Rejoignez notre serveur](https://discord.gg/...)

---

## 🎯 Roadmap

- [ ] Export directe vers TikTok/Instagram
- [ ] Support Twitch API pour VOD temps réel
- [ ] Templates de montage personnalisés
- [ ] Analyses d'audience avancées
- [ ] Extension VSCode pour configuration

---

## 🙏 Remerciements

- [FFmpeg](https://ffmpeg.org/) — Traitement vidéo
- [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) — Transcription audio
- [PySide6](https://www.qt.io/qt-for-python) — GUI Desktop

---

<div align="center">

**Fait avec ❤️ par Yann Andre Olimbo**

[⭐ Étoile ce projet](https://github.com/YourUsername/OnaVideoMaker) si vous l'aimez!

</div>
