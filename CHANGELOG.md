# 📜 Changelog - OnaVideoMaker

Toutes les modifications notables sont documentées dans ce fichier.

---

## [Unreleased]

### À Venir
- 🌍 Export directe vers TikTok/Instagram
- 🎬 Support Twitch API pour VOD temps réel
- 🎨 Templates de montage personnalisés
- 📊 Analyses d'audience avancées
- 🔧 Extension VSCode pour configuration

---

## [1.5.0] - Préparation de la release

### Ajouté
- Style « Réaction streamer » : webcam et jeu à parts égales en mode Gaming, avec des sous-titres courts et animés.

### Amélioré
- « Nombre de vidéos » va maintenant de 3 à 20.
- La case « Vérifier chaque plan avant le rendu » est supprimée : elle faisait doublon avec « Choisir et placer mes mèmes pour chaque clip », qui ouvre le même studio avant chaque rendu.
- Mode gaming : les combats sont inclus en entier. Le début et la fin de chaque clip sont ajustés à partir du mouvement à l'image (hors webcam) et du volume sonore, jusqu'à 30 s avant et 40 s après, dans une limite de 3 min.
- Les passages d'action sans parole ne sont plus supprimés par les jump cuts.
- Les clips ne coupent plus une phrase en plein milieu au début ou à la fin.
- Variété des mèmes et des sons : chaque fichier est utilisé une fois avant qu'un autre ne soit répété, aucun mème ni son n'est répété dans un même clip, et l'historique d'utilisation (`work/asset_usage.json`) est conservé d'une vidéo à l'autre pour proposer d'abord les fichiers les moins utilisés.

### Supprimé
- Option Giphy (clé API et téléchargement de mèmes web) : seuls les mèmes de `assets/memes/` sont utilisés. Les fichiers déjà téléchargés restent utilisables.

### Corrigé
- Son : le volume final est mesuré sur le mix réel et ramené à -14 LUFS (au lieu d'écarts de -13 à -17 LUFS), avec un limiteur à -1,5 dBTP pour éviter la saturation. Les bruitages sont mesurés et réglés automatiquement 4 LU sous la voix, au lieu de varier de -28 à -9 LUFS selon le fichier.
- Les clips MP4 sont exportés en H.264 4:2:0 pour être lisibles par les lecteurs Windows qui ne prennent pas en charge le H.264 4:4:4.
- Mode gaming avec détection automatique de la webcam : si aucune webcam n'est trouvée, le clip passe en mise en page gameplay plein cadre au lieu d'afficher en haut un zoom flou de l'interface du jeu.
- Les mèmes placés automatiquement ne recouvrent plus les sous-titres : ils sont décalés juste au-dessus (ou en dessous si la place manque).
- Les clips des modes gaming et normal sont exportés avec des pixels carrés (SAR 1:1), comme le mode gameplay seul.
- Un sous-titre n'affiche plus un mot coupé comme « 'est » quand le clip commence au milieu d'une élision : le mot complet « c'est » est affiché.

---

## [1.4.0] - Préparation de la release

### ✨ Ajouté
- Mentions de licences tierces (`THIRD_PARTY_NOTICES.md`, FFmpeg GPL v3) incluses dans l'installateur et le zip.- Styles visuels optionnels (étalonnage, effets, stabilisation, sous-titres animés) : liste « Style visuel », désactivée par défaut. Voir `ENHANCEMENTS_GUIDE.md`.
- Bibliothèque de mèmes et de musiques : import de fichiers sans connaître les dossiers, choix automatique ou manuel.
- Éditeur visuel façon logiciel de montage : aperçu vidéo, timeline, mèmes déplaçables à la souris et redimensionnables dans le temps. La transcription n'y apparaît plus ; les sous-titres restent dans les vidéos finales.
- Option « Nombre de vidéos » (3 à 10) : l'IA propose au moins ce nombre d'extraits, complétés au besoin par des fenêtres de secours.
- Option « Sans mèmes » conservée et prioritaire sur le choix manuel.
- Option « Sans sons de mèmes » (aucun bruitage) et, dans le studio de vérification, ajout de sons de mèmes à choisir, importer et placer à un moment précis (aussi par mème personnel).

### 🔧 Corrigé
- Les mèmes qui n'apparaîtraient pas dans le rendu (fichier absent, hors des segments conservés, visible moins de 0,2 s) sont retirés du plan avant la vérification, avec leur bruitage associé.
- Une coupe de l'IA qui dépasse de quelques dixièmes de seconde la fin du clip est ramenée à la durée du clip au lieu d'arrêter le montage.
- Le cache de transcription est propre à chaque vidéo (chemin, taille et date) : deux vidéos de même nom ne se mélangent plus.
- Les clés API mémorisées sont chiffrées avec Windows (DPAPI) ; les anciennes clés en clair restent lisibles.

### ℹ️ Notes
- L'aperçu est indicatif : zooms, transitions, sous-titres, musiques et bruitages ne sont appliqués qu'au rendu final.
- Au premier montage, Whisper télécharge son modèle : une connexion Internet est nécessaire.

---

## [1.3.0] - Préparation de la release

### ✨ Ajoutées
- Mode gaming avec réglages manuels de la webcam et préservation des actions de jeu.
- Suivi local des événements League of Legends et détection visuelle OCR expérimentale.
- Choix des mèmes et bruitages selon le ton, avec descriptions locales facultatives.
- Vérification facultative du plan et suppression des effets avant le rendu.
- Musique de fond locale facultative, atténuée pendant les paroles détectées.
- Build Windows sans médias personnels et création d'une release GitHub en brouillon.

### ✅ Vérifications
- Tests automatisés des fournisseurs, modes, plans et rendus audio/vidéo.
- Avant publication : tester l'installateur avec une VOD et un fournisseur LLM réels,
  puis vérifier les licences des composants redistribués.

---

## [1.0.4] - 2024-01-15

### ✨ Ajoutées
- **Prévisualisation Caméra en Temps Réel** 📷
  - Nouveau bouton "👁 Prévisualiser la caméra" dans la section Configuration
  - Aperçu visuel avec représentation graphique XY sur fond 1920x1080
  - Mise à jour automatique lors de la modification des paramètres
  - Interface intuitive avec fenêtre de dialogue moderne

- **Interface Utilisateur Modernisée** ✨
  - Thème Tailwind/Slate avec couleurs actualisées
  - Fond noir bleuté (#0f172a) pour meilleure lisibilité
  - Bleus modernes (#3b82f6, #60a5fa) pour éléments actifs
  - Gradients dégradés sur barre de progression
  - Meilleure typographie avec Segoe UI
  - Boutons améliorés avec états hover/pressed
  - Champs de saisie avec focus states

- **Documentation Améliorée** 📖
  - Nouveau guide complet [GUIDE_CAMERA_PREVIEW.md](./GUIDE_CAMERA_PREVIEW.md)
  - Guide d'utilisation pas à pas pour prévisualisation caméra
  - Tableau des paramètres avec plages et valeurs par défaut

### 🔧 Modifiées
- Classe `CameraPreviewDialog` pour nouvelle fenêtre de prévisualisation
- Méthodes `_on_camera_value_changed()` et `_show_camera_preview()`
- CSS/StyleSheet complet de l'application desktop

### ✅ Corrigées
- Résolution complète des conflits de merge
- Support conservé du multi-fournisseur LLM
- Compatibilité maintenue avec fonctionnalités existantes

---

## [1.0.3] - 2023-12-20

### ✨ Ajoutées
- Support multi-fournisseur LLM
  - OpenAI GPT-4, GPT-4o
  - Anthropic Claude
  - Groq
  - Ollama (local)
- Intégration Giphy pour mèmes web
- Paramètres caméra configurables (X, Y, largeur, hauteur)

### 🔧 Modifiées
- Architecture agents pour meilleures performances
- Optimisation détection moments viraux
- Meilleure gestion des erreurs API

### ✅ Corrigées
- Bug caméra position non sauvegardée
- Problème FFmpeg sur certains systèmes
- Erreurs transcription Whisper

---

## [1.0.2] - 2023-12-01

### ✨ Ajoutées
- Mode desktop avec GUI PySide6
- Support montage 9:16 optimisé
- Insertion mèmes personnalisés
- Bruitages et musique de fond

### 🔧 Modifiées
- Workflow montage pour meilleure qualité
- Gestion mémoire sur vidéos longues
- Performance transcription audio

### ✅ Corrigées
- Crash montage sur vidéos > 2h
- Sous-titres mal synchronisés
- Export vidéo corrompue

---

## [1.0.1] - 2023-11-15

### ✨ Ajoutées
- Interface Streamlit principale
- Support VOD Twitch
- Agents IA multi-tâches
- Sous-titrage automatique Whisper

### 🔧 Modifiées
- Première version publique
- Configuration initiale LLM
- Workflow de base

---

## [1.0.0] - 2023-11-01

### ✨ Ajoutées
- **Version initiale** 🚀
- Pipeline d'analyse VOD
- Détection moments clés
- Montage automatisé
- Support multi-agents IA

---

## 📋 Format des Commits

Nous utilisons le [Conventional Commits](https://www.conventionalcommits.org/):

- `feat:` Nouvelle fonctionnalité
- `fix:` Correction de bug
- `docs:` Documentation
- `style:` Formatage (pas de logique)
- `refactor:` Restructuration du code
- `perf:` Amélioration performance
- `test:` Ajout/modification tests
- `chore:` Maintenance (deps, build, etc.)

**Exemples:**
```
feat: ajouter prévisualisation caméra temps réel
fix: corriger bug détection mèmes
docs: améliorer guide installation
```

---

## 🔗 Ressources

- [Contributing Guide](./CONTRIBUTING.md) — Comment contribuer
- [Camera Preview Guide](./GUIDE_CAMERA_PREVIEW.md) — Utilisation caméra
- [README](./README.md) — Documentation principale

---

<div align="center">

**Merci de suivre l'évolution d'OnaVideoMaker!**

[⬆️ Retour en haut](#-changelog---onavideomaker)

</div>
