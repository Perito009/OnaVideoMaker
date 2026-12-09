# Mentions de composants tiers

OnaVideoMaker embarque ou utilise les composants suivants, sous leurs licences respectives.

## FFmpeg (embarqué : `bin\ffmpeg.exe`)

- Version : 9.1 « essentials » de gyan.dev, compilée avec `--enable-gpl --enable-version3` : le binaire est sous licence **GNU GPL v3 ou ultérieure**.
- Il est lancé comme programme séparé et n'est pas lié au code d'OnaVideoMaker.
- Code source et licence : <https://ffmpeg.org/download.html> et <https://www.gyan.dev/ffmpeg/builds/>
- Licence : <https://www.gnu.org/licenses/gpl-3.0.html>
- Le binaire intègre notamment x264, x265, libvidstab, libass et d'autres bibliothèques sous leurs propres licences (liste : `ffmpeg.exe -version`).

## Autres composants principaux

| Composant | Licence |
|---|---|
| Qt for Python (PySide6) | LGPL v3 |
| faster-whisper, CTranslate2 | MIT |
| Modèles Whisper (OpenAI) | MIT, téléchargés au premier lancement |
| OpenCV, PyAV, requests, openai | Apache 2.0 / BSD / LGPL |
| YuNet (détection de visage) | Apache 2.0 |

Les mèmes, bruitages et musiques que vous ajoutez restent soumis à leurs propres droits : n'utilisez que des contenus que vous avez le droit de diffuser.
