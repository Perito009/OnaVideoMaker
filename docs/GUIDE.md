# Guide d'utilisation

## 1. Préparer
- **Clé LLM** : choisis un fournisseur et crée une clé auprès de [OpenAI](https://platform.openai.com/api-keys), [Groq](https://console.groq.com/keys), [Mistral AI](https://console.mistral.ai/), [Google Gemini](https://aistudio.google.com/apikey) ou [DeepSeek](https://platform.deepseek.com/api_keys). Chaque fournisseur possède ses propres quotas et tarifs.
- **Clé Giphy** (optionnelle) : https://developers.giphy.com/ – permet de télécharger des mèmes manquants.
- Pour les mèmes et la musique, utilise les boutons d'ajout dans **Mode de montage** : l'application copie les fichiers pour toi. Les bruitages peuvent être ajoutés via **Ouvrir le dossier des mèmes / SFX**.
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
| Sans mèmes | Désactive les mèmes locaux et les recherches en ligne pour tous les clips, sans désactiver les bruitages. |
| Choisir mes mèmes | Ajoute des images ou vidéos, ouvre-les pour les voir et coche celles que l'IA peut utiliser. L'IA n'ajoute un mème que si elle le juge adapté ; elle peut aussi rechercher en ligne. |
| Choisir et placer mes mèmes pour chaque clip | Avant chaque rendu, ajoute tes propres mèmes et choisis leur moment, leur durée et leur position. L'IA ne sélectionne aucun mème dans ce mode. |
| Ajouter une musique de fond | Ajoute tes pistes et choisis-en une pour tous les clips, ou laisse l'IA choisir. |

## 3. Lancer
1. **Parcourir…** pour la VOD, puis (optionnel) le chat JSON.
2. **Lancer les agents IA et monter les clips**.
3. Suis la progression et les logs en direct. **Annuler** arrête après l'étape en cours.

![Traitement](img/02-traitement.png)

Pour examiner chaque plan avant son rendu, active **Vérifier chaque plan avant le rendu**.
Le studio affiche l'aperçu du clip et sa timeline. Utilise **Lire** ou clique sur la
timeline pour naviguer dans les segments conservés. Décoche les mèmes, sons ou la
musique à retirer ; tu peux déplacer un mème de l'IA sur l'aperçu ou sur la piste
**MÈMES**. Annuler arrête le montage en cours.

Pour un contrôle manuel, active **Choisir et placer mes mèmes pour chaque clip**.
Avant chaque rendu, clique sur **Ajouter un mème à ce clip**, sélectionne un fichier
ou importe-le. Fais glisser le mème sur l'image pour le placer, et sa barre sur la
timeline pour choisir le moment. Glisse le bord droit de sa barre pour changer sa durée.
Tu peux aussi utiliser les champs de réglage, ajouter plusieurs mèmes ou n'en ajouter
aucun. Les secondes correspondent au clip final après les coupes. **Sans mèmes**
désactive aussi le mode manuel.

L'aperçu lit l'image et le son de la source avec un cadrage indicatif ; les mèmes
animés y sont représentés par une image fixe. Les zooms, transitions, sous-titres,
bruitages et musiques sont ajoutés lors du rendu final. La transcription n'est pas
affichée dans l'éditeur et les sous-titres restent activés à l'export. Vérifie le clip
final avant publication.
Si le lecteur indique que Qt Multimedia est absent, installe les dépendances du
projet avec `pip install -r requirements.txt` dans l'environnement Python utilisé.

## 4. Récupérer les clips
Double-clique un clip dans la liste pour le lire, ou ouvre le dossier de sortie. Fichiers : `<vod>_<clip>_<titre>.mp4`.

## Conseils
- La première transcription est la plus longue ; elle est mise en cache dans `work/`.
- En cas d'erreur 429, vérifie les crédits ou quotas du fournisseur, ou sélectionne un autre fournisseur et sa clé. Changer de modèle chez le même fournisseur ne recharge pas les crédits.
- La transcription et les données du chat sont transmises au fournisseur LLM choisi.
- Teste d'abord avec `small` sur une VOD courte.
- Les clips sont en 1080×1920 : relis-les avant de publier.
- Les sous-titres sont affichés en blanc, avec contour noir et marge inférieure
  pour les interfaces mobiles. Le jaune suit le mot prononcé selon les
  horodatages Whisper. En cas de débit rapide, les mots sont regroupés pour
  laisser plus de temps de lecture.
- Une source de faible résolution reste floue après agrandissement. Vérifie le
  cadrage webcam dans l'aperçu, notamment si la disposition change pendant la VOD.
- Les fichiers intermédiaires privilégient la qualité pour limiter les pertes
  lors des réencodages ; ils peuvent occuper davantage d'espace dans `work/`.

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

Active **Ajouter une musique de fond**, puis clique sur **Ajouter mes musiques…** et
sélectionne un ou plusieurs fichiers sur ton ordinateur. L'application en garde une copie.
Choisis une piste dans la liste pour l'utiliser dans tous les clips ; **Écouter la musique
choisie** l'ouvre dans ton lecteur habituel. Tu peux aussi sélectionner **Laisser l'IA
choisir** : elle choisit selon le contexte et les descriptions, et peut laisser un clip
sans musique si aucune piste ne convient. L'option est désactivée par défaut. Vérifie
que la piste choisie convient au ton de tes clips.
Le logiciel répète la piste si nécessaire et baisse son volume aux moments des paroles
détectées par Whisper. Cette atténuation dépend donc de la transcription et ne garantit
pas de détecter toutes les voix. Écoute le résultat avant publication et utilise
uniquement des pistes dont tu possèdes les droits nécessaires.
