# Guide d'utilisation

## 1. Préparer
- **Clé LLM** : choisis un fournisseur et crée une clé auprès de [OpenAI](https://platform.openai.com/api-keys), [Groq](https://console.groq.com/keys), [Mistral AI](https://console.mistral.ai/), [Google Gemini](https://aistudio.google.com/apikey) ou [DeepSeek](https://platform.deepseek.com/api_keys). Chaque fournisseur possède ses propres quotas et tarifs.
- **Clé Giphy** (optionnelle) : https://developers.giphy.com/ – permet de télécharger des mèmes manquants.
- Place tes mèmes (`.mp4`, `.gif`) et bruitages (`.mp3`) via le bouton **Ouvrir le dossier des mèmes / SFX**.
- L'installateur ne contient pas de mèmes, bruitages ou musiques personnels : ajoute les tiens si nécessaire.
- Chat Twitch : exporte-le en JSON (ex. TwitchDownloader) avec le **même nom** que la VOD (`ma_vod.mp4` → `ma_vod.json`) pour qu'il soit détecté automatiquement.

## 2. Configurer
![Accueil](img/01-accueil.png)

| Réglage | Rôle |
|---|---|
| Fournisseur LLM | OpenAI, Groq, Mistral AI, Google Gemini ou DeepSeek ; aucun changement automatique de fournisseur. |
| Clé API LLM / Giphy | Utilise la clé du fournisseur choisi. « Mémoriser » les enregistre en clair sur ce PC. Les clés LLM sont séparées par fournisseur. |
| Modèle LLM | Choisis un modèle proposé ou saisis l'identifiant d'un modèle compatible avec Chat Completions et le mode JSON. La disponibilité et la taille de contexte dépendent du fournisseur. |
| Whisper | `small` rapide, `medium` équilibré, `large-v3` précis. |
| Matériel | `auto` (GPU NVIDIA si possible, sinon CPU). |
| Webcam L/H/X/Y | Zone de ta facecam dans la source 1080p, affichée en haut du clip. |

## 3. Lancer
1. **Parcourir…** pour la VOD, puis (optionnel) le chat JSON.
2. **Lancer les agents IA et monter les clips**.
3. Suis la progression et les logs en direct. **Annuler** arrête après l'étape en cours.

![Traitement](img/02-traitement.png)

Pour examiner chaque plan avant son rendu, active **Vérifier chaque plan avant le rendu**.
La fenêtre présente les coupes, la transcription source et les effets prévus ; décoche
individuellement les mèmes, sons ou la musique à retirer, puis continue le rendu. Annuler ferme le
montage en cours. Cet aperçu ne lit pas la vidéo et ne permet pas de modifier les coupes
ni les sous-titres.

## 4. Récupérer les clips
Double-clique un clip dans la liste pour le lire, ou ouvre le dossier de sortie. Fichiers : `<vod>_<clip>_<titre>.mp4`.

## Conseils
- La première transcription est la plus longue ; elle est mise en cache dans `work/`.
- En cas d'erreur 429, vérifie les crédits ou quotas du fournisseur, ou sélectionne un autre fournisseur et sa clé. Changer de modèle chez le même fournisseur ne recharge pas les crédits.
- La transcription et les données du chat sont transmises au fournisseur LLM choisi.
- Teste d'abord avec `small` sur une VOD courte.
- Les clips sont en 1080×1920 : relis-les avant de publier.

## Décrire les mèmes et bruitages

Facultativement, crée `descriptions.json` dans le dossier `assets` ouvert depuis l'application.
Les noms doivent correspondre exactement aux fichiers dans `memes`, `sfx` ou `music` :

```json
{
  "memes": {
    "reaction.mp4": {"description": "Un joueur surpris", "tone": "funny"}
  },
  "sfx": {
    "ambiance.mp3": {"description": "Tension discrète", "tone": "serious"}
  },
  "music": {
    "piste.mp3": {"description": "Musique calme et tendue", "tone": "serious"}
  }
}
```

Les tons acceptés sont `serious`, `funny` et `neutral`. La description et le ton sont
facultatifs. Le fichier est envoyé au LLM pour les médias disponibles ; n'y mets pas
d'informations confidentielles. Sans fichier, le comportement existant est conservé.
Un JSON ou un ton invalide interrompt le montage avec un message d'erreur.

## Musique de fond locale

Ajoute tes fichiers audio dans le dossier `assets/music` puis active **Ajouter une musique
de fond locale**. L'option est désactivée par défaut. L'IA choisit une piste selon le
contexte et les descriptions ; si aucune ne convient, le clip reste sans musique.
Le logiciel répète la piste si nécessaire et baisse son volume aux moments des paroles
détectées par Whisper. Cette atténuation dépend donc de la transcription et ne garantit
pas de détecter toutes les voix. Écoute le résultat avant publication et utilise
uniquement des pistes dont tu possèdes les droits nécessaires.
