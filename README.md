
# ðŸŽ¬ OnaVideoMaker

Studio de clipping IA pour streamers Twitch : Ã  partir d'une VOD (et du chat), l'application repÃ¨re les meilleurs moments, puis monte automatiquement des clips verticaux **9:16** prÃªts pour TikTok / Shorts / Reels (jump cuts, zooms, mÃ¨mes, bruitages, sous-titres).

![Interface](docs/img/01-accueil.png)

## FonctionnalitÃ©s
- DÃ©tection des **pics d'activitÃ© du chat** Twitch (JSON)
- **Transcription mot Ã  mot** (faster-whisper, GPU ou CPU)
- **Agent 1 â€“ DÃ©tective** : choisit les extraits viraux (20â€“55 s)
- **Agent 2 â€“ Monteur** : jump cuts, zooms, mÃ¨mes locaux ou Giphy, SFX
- Fournisseurs LLM au choix : OpenAI, Groq, Google Gemini et DeepSeek, avec modÃ¨le personnalisable
- Rendu **FFmpeg** 1080Ã—1920 : facecam + gameplay + sous-titres
- Suivi du temps Ã©coulÃ© et estimation du temps restant pendant le traitement
- Transcription CPU rÃ©glable jusqu'Ã  tous les cÅ“urs disponibles, avec progression dÃ©taillÃ©e des tÃ©lÃ©chargements de mÃ¨mes
- VÃ©rification des nouvelles versions au dÃ©marrage avec accÃ¨s direct Ã  l'installateur
- Import rapide des vidÃ©os et chats par glisser-dÃ©poser; taille de la VOD affichÃ©e avant le traitement
- Application Windows native (PySide6), sans Python requis

## Installation (Windows)
**[TÃ©lÃ©charger OnaVideoMaker pour Windows](https://github.com/Perito009/OnaVideoMaker/releases/latest/download/OnaVideoMaker-Setup.exe)** â€” lance l'installateur tÃ©lÃ©chargÃ© et suis les Ã©tapes. Aucun Python Ã  installer.

Tes fichiers sont stockÃ©s dans `Documents\OnaVideoMaker` (`input`, `output`, `work`, `assets`).

Une version portable (Ã  dÃ©compresser) est aussi disponible sur la page [Releases](https://github.com/Perito009/OnaVideoMaker/releases).

### Depuis les sources
```powershell
pip install -r requirements.txt
python desktop_app.py
```
FFmpeg doit Ãªtre dans le `PATH` (ou copiÃ© dans `bin\ffmpeg.exe`).

### Construire l'exÃ©cutable
```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```
Produit `dist\OnaVideoMaker\OnaVideoMaker.exe`, un ZIP et, si [Inno Setup](https://jrsoftware.org/isinfo.php) est installÃ©, `OnaVideoMaker-Setup.exe`. La publication GitHub se dÃ©clenche automatiquement Ã  la crÃ©ation d'un tag `v*` (par exemple `v1.0.3`).

## Utilisation rapide
Voir le **[guide pas Ã  pas illustrÃ©](docs/GUIDE.md)**.

1. Choisis un fournisseur LLM, puis saisis sa clÃ© API et Ã©ventuellement une clÃ© **Giphy**.
2. Choisis ta VOD `.mp4` et, si tu l'as, le chat `.json`.
3. RÃ¨gle le cadrage de ta webcam.
4. Clique sur **Lancer les agents IA**.
5. Les clips apparaissent dans la liste et dans le dossier `output`.

## Structure
```
input/    VODs et chats JSON
assets/   memes/ (vidÃ©os) et sfx/ (sons)
work/     fichiers temporaires (transcription, plans JSON)
output/   clips finaux
main.py   pipeline (chat, Whisper, agents, FFmpeg)
desktop_app.py  interface Windows
app.py    ancienne interface web Streamlit (dev)
```

## DÃ©pannage
- **Â« FFmpeg a Ã©chouÃ© Â»** : le message contient la fin du log FFmpeg ; vÃ©rifie les chemins et le format de la vidÃ©o.
- **GPU indisponible** : bascule automatique sur le CPU (plus lent) ; choisis `small` pour accÃ©lÃ©rer.
- **Pas de mÃ¨mes web** : renseigne une clÃ© Giphy.
- **Erreur 429 ou crÃ©dits Ã©puisÃ©s** : vÃ©rifie le quota et la facturation du fournisseur sÃ©lectionnÃ©, ou choisis un autre fournisseur avec sa propre clÃ©. Les quotas et tarifs sont propres Ã  chaque fournisseur.
- **ModÃ¨le indisponible** : vÃ©rifie son identifiant et son accÃ¨s auprÃ¨s du fournisseur ; tu peux saisir un autre modÃ¨le compatible avec les rÃ©ponses JSON.
- Les mÃ¨mes et SFX ne sont pas dans le dÃ©pÃ´t : place les tiens dans `assets/memes` et `assets/sfx`.

## ConfidentialitÃ©
Les clÃ©s API ne sont enregistrÃ©es (en clair dans `%APPDATA%\OnaVideoMaker\settings.json`) que si tu coches Â« MÃ©moriser Â». Les transcriptions et les donnÃ©es du chat sont envoyÃ©es au fournisseur LLM sÃ©lectionnÃ© pour l'analyse.

## Licence
[MIT](LICENSE)


