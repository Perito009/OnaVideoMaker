# 🎬 OnaVideoMaker

Studio de clipping IA pour streamers Twitch : à partir d'une VOD (et du chat), l'application repère les meilleurs moments, puis monte automatiquement des clips verticaux **9:16** prêts pour TikTok / Shorts / Reels (jump cuts, zooms, mèmes, bruitages, sous-titres).

![Interface](docs/img/01-accueil.png)

## Fonctionnalités
- Détection des **pics d'activité du chat** Twitch (JSON)
- **Transcription mot à mot** (faster-whisper, GPU ou CPU)
- **Agent 1 – Détective** : choisit les extraits viraux (20–55 s)
- **Agent 2 – Monteur** : jump cuts, zooms, mèmes locaux ou Giphy, SFX
- Rendu **FFmpeg** 1080×1920 : facecam + gameplay + sous-titres
- Application Windows native (PySide6), sans Python requis

## Installation (Windows)
1. Télécharge `OnaVideoMaker-Windows.zip` depuis la page [Releases](../../releases) (si disponible).
2. Décompresse, puis lance `OnaVideoMaker.exe`.

Tes fichiers sont stockés dans `Documents\OnaVideoMaker` (`input`, `output`, `work`, `assets`).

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
Produit `dist\OnaVideoMaker\OnaVideoMaker.exe` et un ZIP. Si [Inno Setup](https://jrsoftware.org/isinfo.php) est installé, `OnaVideoMaker-Setup.exe` est aussi généré.

## Utilisation rapide
Voir le **[guide pas à pas illustré](docs/GUIDE.md)**.

1. Saisis ta clé **OpenAI** (obligatoire) et éventuellement **Giphy**.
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
- Les mèmes et SFX ne sont pas dans le dépôt : place les tiens dans `assets/memes` et `assets/sfx`.

## Confidentialité
Les clés API ne sont enregistrées (dans `%APPDATA%\OnaVideoMaker\settings.json`) que si tu coches « Mémoriser ». Les transcriptions sont envoyées à OpenAI pour l'analyse.

## Licence
[MIT](LICENSE)
