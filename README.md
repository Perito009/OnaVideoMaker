# 🎬 OnaVideoMaker — Studio IA Twitch

**Studio de clipping automatisé avec IA pour Twitch** | Analyse VOD & Chat | Détection de moments viraux | Montage 9:16 avec zooms, mèmes et sous-titres

![OnaVideoMaker](https://img.shields.io/badge/Python-3.11-blue?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-green)
![Status](https://img.shields.io/badge/Status-Active-brightgreen)
Lien de telechargement windows : [Télécharger](https://github.com/Perito009/OnaVideoMaker/releases)

L'installateur Windows inclut Qt Multimedia pour l'aperçu vidéo : aucune
installation séparée de ce module n'est nécessaire.

### 🎥 Tutoriel vidéo (1 min 30)

[▶ Regarder le tutoriel : comment fonctionne OnaVideoMaker](docs/video/OnaVideoMaker-Tutoriel-FR.mp4)

Le tutoriel s'ouvre automatiquement au premier lancement de l'application. Tu
peux le revoir à tout moment avec le bouton **▶ Tutoriel** en haut de la fenêtre.

---

## ✨ Fonctionnalités Principales

### 🤖 **Multi-Agents IA**
- **Agent 1** : Analyse VOD & Chat Twitch, détecte moments viraux
- **Agent 2** : plan de montage, sélection de mèmes, bruitages et musique facultative
- **Rendu FFmpeg** : montage automatisé avec zooms, transitions et sous-titres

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
- Insertion de mèmes personnalisés, désactivable avec l'option « Sans mèmes »
- Bruitages et musique de fond locale facultative
- Import et sélection des mèmes et musiques depuis l'interface, sans gestion manuelle des dossiers
- Placement manuel facultatif des mèmes pour chaque clip avant le rendu
- Studio facultatif : aperçu vidéo, timeline et placement des mèmes à la souris avant le rendu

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
- **Python 3.11** (version utilisée pour les tests Windows et la release)
- **FFmpeg** (fourni pour Windows, à installer manuellement sur Linux/macOS)
- **Git**

### Étapes

1. **Clonez le dépôt**
   ```bash
   git clone https://github.com/Perito009/OnaVideoMaker.git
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
   python -m pip install --require-hashes -r requirements.txt
   ```

4. **Lancez l'application**
   ```bash
   python desktop_app.py
   ```

---

## 📋 Configuration

Saisissez vos clés dans l'interface ou définissez les variables d'environnement
`OPENAI_API_KEY`, `GROQ_API_KEY`, `MISTRAL_API_KEY`, `GEMINI_API_KEY`,
et `DEEPSEEK_API_KEY`. L'application ne charge
pas automatiquement de fichier `.env`. Si « Mémoriser » est activé, les clés sont
chiffrées avec Windows (DPAPI) et ne peuvent être relues que par le même compte
Windows sur ce PC ; hors Windows, elles restent en clair.

> **Premier lancement :** le modèle Whisper choisi est téléchargé au premier
> montage ; une connexion Internet est donc nécessaire à ce moment-là.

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
2. **Entrez vos clés API** ; la mémorisation locale est facultative
3. **Sélectionnez votre modèle** et options de montage
4. **Sélectionnez une vidéo locale**, ainsi que le chat JSON facultatif
5. **Lancez l'analyse** et laissez les agents travailler
6. **Ouvrez** les clips montés depuis la liste ou le dossier de sortie

Besoin d'une démo ? Clique sur **▶ Tutoriel** dans l'en-tête ou regarde
[la vidéo du tutoriel](docs/video/OnaVideoMaker-Tutoriel-FR.mp4).

### Mode Desktop (GUI)
```bash
python desktop_app.py
```

### Mode CLI
```bash
python main.py
```
Le mode CLI recherche une vidéo MP4 dans `input` et écrit les clips dans `output`.
Il utilise la variable d'environnement `OPENAI_API_KEY`.

---

## 📁 Structure du Projet

```
OnaVideoMaker/
├── desktop_app.py            # Interface Windows (PySide6)
├── main.py                   # Pipeline d'analyse et montage
├── llm_providers.py          # Gestion des providers LLM
├── requirements.in           # Dépendances runtime à maintenir
├── requirements.txt          # Verrou runtime avec hashes
├── requirements-dev.in       # Dépendances runtime, test et audit
├── requirements-dev.txt      # Verrou de développement avec hashes
├── GUIDE_CAMERA_PREVIEW.md   # Guide détaillé caméra
├── CHANGELOG_v1.0.4.md       # Historique des versions
├── assets/
│   ├── memes/               # Mèmes locaux (PNG/GIF)
│   ├── sfx/                 # Bruitages
│   └── music/               # Musique locale facultative
├── input/                   # Fichiers d'entrée (VOD, etc.)
├── output/                  # Clips montés générés
├── docs/                    # Documentation additionnelle
│   └── video/               # Tutoriel vidéo affiché dans l'application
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

Le journal de la dernière exécution de l'interface se trouve dans
`%APPDATA%\OnaVideoMaker\last_run.log`. Les fichiers de travail et les plans sont
dans `work`. Ne partagez les journaux qu'après vérification de leur contenu.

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
- Vérifiez la clé API du fournisseur choisi dans l'interface
- Testez la connexion réseau
- Consultez le journal de la dernière exécution dans `%APPDATA%\OnaVideoMaker\last_run.log`

### Voix absente du montage
- Écoutez la vidéo source avant de lancer le montage. Si elle contient plusieurs pistes audio, vérifiez que le microphone est audible sur la première : c'est celle utilisée pour la transcription et le rendu.
- Si la voix n'a pas été enregistrée, l'export ne peut pas la récupérer.

### Problème de mèmes
- Assurez-vous que `assets/memes/` contient des fichiers PNG/GIF
- Donnez des noms explicites aux fichiers ou décrivez-les dans `assets/memes/descriptions.json`
- Vérifiez que le contenu et le ton des fichiers correspondent au clip

---

## 🤝 Contribution

Les contributions sont bienvenues! Pour contribuer:

1. **Forkez** le dépôt
2. **Créez une branche** (`git checkout -b feature/NomFonctionnalité`)
3. **Committez** vos changements (`git commit -m 'Ajout: Description'`)
4. **Poussez** vers la branche (`git push origin feature/NomFonctionnalité`)
5. **Ouvrez une Pull Request**

Consultez [CONTRIBUTING.md](./CONTRIBUTING.md) pour les normes de code.

---

## 📝 Changelog

Voir [CHANGELOG.md](./CHANGELOG.md) pour l'historique.

---

## 📄 License

Ce projet est licencié sous la licence [MIT](./LICENSE). L'application embarque FFmpeg (GPL v3) et d'autres composants tiers : voir [THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).

---

## 💬 Support

- 🐛 **Issues**: [GitHub Issues](https://github.com/Perito009/OnaVideoMaker/issues)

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

[⭐ Étoile ce projet](https://github.com/Perito009/OnaVideoMaker) si vous l'aimez!

</div>
