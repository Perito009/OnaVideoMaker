# 🎬 OnaVideoMaker

Studio de clipping IA pour streamers Twitch : à partir d'une VOD (et du chat), l'application repère les meilleurs moments, puis monte automatiquement des clips verticaux **9:16** prêts pour TikTok / Shorts / Reels (jump cuts, zooms, mèmes, bruitages, sous-titres).

![Interface](docs/img/01-accueil.png)

## Fonctionnalités
- Détection des **pics d'activité du chat** Twitch (JSON)
- **Transcription mot à mot** (faster-whisper, GPU ou CPU)
- **Agent 1 – Détective** : choisit les extraits viraux (20–55 s)
- **Agent 2 – Monteur** : jump cuts, zooms, mèmes locaux ou Giphy, SFX
- Fournisseurs LLM au choix : OpenAI, Groq, Google Gemini et DeepSeek, avec modèle personnalisable
- Rendu **FFmpeg** 1080×1920 : facecam + gameplay + sous-titres
- Suivi du temps écoulé et estimation du temps restant pendant le traitement
- Transcription CPU réglable jusqu'à tous les cœurs disponibles, avec progression détaillée des téléchargements de mèmes
- Vérification des nouvelles versions au démarrage avec accès direct à l'installateur
- Import rapide des vidéos et chats par glisser-déposer; taille de la VOD affichée avant le traitement
- Application Windows native (PySide6), sans Python requis

## Installation (Windows)
**[Télécharger OnaVideoMaker pour Windows](https://github.com/Perito009/OnaVideoMaker/releases/latest/download/OnaVideoMaker-Setup.exe)** — lance l'installateur téléchargé et suis les étapes. Aucun Python à installer.

Tes fichiers sont stockés dans `Documents\OnaVideoMaker` (`input`, `output`, `work`, `assets`).

Une version portable (à décompresser) est aussi disponible sur la page [Releases](https://github.com/Perito009/OnaVideoMaker/releases).

### Depuis les sources
```powershell
pip install -r requirements.txt
python desktop_app.py
```
FFmpeg doit être dans le `PATH` (ou copié dans `bin\ffmpeg.exe`).

### Construire l'exécutable
```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```
Produit `dist\OnaVideoMaker\OnaVideoMaker.exe`, un ZIP et, si [Inno Setup](https://jrsoftware.org/isinfo.php) est installé, `OnaVideoMaker-Setup.exe`. La publication GitHub se déclenche automatiquement à la création d'un tag `v*` (par exemple `v1.0.3`).

## Utilisation rapide
Voir le **[guide pas à pas illustré](docs/GUIDE.md)**.

1. Choisis un fournisseur LLM, puis saisis sa clé API et éventuellement une clé **Giphy**.
2. Choisis ta VOD `.mp4` et, si tu l'as, le chat `.json`.
3. Règle le cadrage de ta webcam.
4. Clique sur **Lancer les agents IA**.
5. Les clips apparaissent dans la liste et dans le dossier `output`.

## Structure
```
input/    VODs et chats JSON
assets/   memes/ (vidéos) et sfx/ (sons)
work/     fichiers temporaires (transcription, plans JSON)
output/   clips finaux
main.py   pipeline (chat, Whisper, agents, FFmpeg)
desktop_app.py  interface Windows
app.py    ancienne interface web Streamlit (dev)
```

## Dépannage
- **« FFmpeg a échoué »** : le message contient la fin du log FFmpeg ; vérifie les chemins et le format de la vidéo.
- **GPU indisponible** : bascule automatique sur le CPU (plus lent) ; choisis `small` pour accélérer.
- **Pas de mèmes web** : renseigne une clé Giphy.
- **Erreur 429 ou crédits épuisés** : vérifie le quota et la facturation du fournisseur sélectionné, ou choisis un autre fournisseur avec sa propre clé. Les quotas et tarifs sont propres à chaque fournisseur.
- **Modèle indisponible** : vérifie son identifiant et son accès auprès du fournisseur ; tu peux saisir un autre modèle compatible avec les réponses JSON.
- Les mèmes et SFX ne sont pas dans le dépôt : place les tiens dans `assets/memes` et `assets/sfx`.

## Confidentialité
Les clés API ne sont enregistrées (en clair dans `%APPDATA%\OnaVideoMaker\settings.json`) que si tu coches « Mémoriser ». Les transcriptions et les données du chat sont envoyées au fournisseur LLM sélectionné pour l'analyse.

## Licence
[MIT](LICENSE)
