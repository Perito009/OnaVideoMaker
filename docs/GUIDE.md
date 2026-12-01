# Guide d'utilisation

## 1. Préparer
- **Clé OpenAI** : https://platform.openai.com/api-keys (obligatoire).
- **Clé Giphy** (optionnelle) : https://developers.giphy.com/ – permet de télécharger des mèmes manquants.
- Place tes mèmes (`.mp4`, `.gif`) et bruitages (`.mp3`) via le bouton **Ouvrir le dossier des mèmes / SFX**.
- Chat Twitch : exporte-le en JSON (ex. TwitchDownloader) avec le **même nom** que la VOD (`ma_vod.mp4` → `ma_vod.json`) pour qu'il soit détecté automatiquement.

## 2. Configurer
![Accueil](img/01-accueil.png)

| Réglage | Rôle |
|---|---|
| Clé OpenAI / Giphy | Accès aux agents IA et aux mèmes web. « Mémoriser » les garde sur ce PC. |
| Modèle LLM | `gpt-4o-mini` (économique) par défaut. |
| Whisper | `small` rapide, `medium` équilibré, `large-v3` précis. |
| Matériel | `auto` (GPU NVIDIA si possible, sinon CPU). |
| Webcam L/H/X/Y | Zone de ta facecam dans la source 1080p, affichée en haut du clip. |

## 3. Lancer
1. **Parcourir…** pour la VOD, puis (optionnel) le chat JSON.
2. **Lancer les agents IA et monter les clips**.
3. Suis la progression et les logs en direct. **Annuler** arrête après l'étape en cours.

![Traitement](img/02-traitement.png)

## 4. Récupérer les clips
Double-clique un clip dans la liste pour le lire, ou ouvre le dossier de sortie. Fichiers : `<vod>_<clip>_<titre>.mp4`.

## Conseils
- La première transcription est la plus longue ; elle est mise en cache dans `work/`.
- Teste d'abord avec `small` sur une VOD courte.
- Les clips sont en 1080×1920 : relis-les avant de publier.
