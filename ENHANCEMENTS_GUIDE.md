# Styles visuels (optionnels)

Disponible dans l'application : **Mode de montage → Style visuel**. Par défaut, « Aucun » conserve le rendu sans effets de style et affiche les mêmes sous-titres synchronisés.

| Style | Étalonnage | Effet | Sous-titres | Stabilisation |
|---|---|---|---|---|
| Rendu cinéma (`cinematic`) | Contraste doux, ombres préservées | Lueur chaude discrète à l'ouverture | Fondu court | Légère |
| Optimisé gameplay (`gaming`) | Froid | Accent RVB au début des zooms planifiés, espacé d'au moins 2 s | Pop léger | Non |
| TikTok/Instagram (`social`) | Vif | Flou de mouvement léger, priorité à l'image courante | Glissé court dans le cadre | Non |
| Dynamique (`dynamic`) | Vif | Zoom progressif sur la durée du clip (jusqu'à 6 %) | Rebond léger | Non |
| Réaction streamer (`streamer_reaction`) | Vif | Webcam et jeu à parts égales en mode Gaming | Majuscules, contour épais et pop court | Non |

## Détails

- **Étalonnage** : `curves` + `eq` (+ `colorbalance` pour chaud/froid), appliqué au cadre vertical avant les mèmes, qui gardent leurs couleurs.
- **Effets** : filtres FFmpeg réels (`rgbashift`, `zoompan`, `tmix`, `drawbox`). Le zoom lent force 30 images/s sur le clip.
- **Stabilisation** : deux passes `vidstabdetect` / `vidstabtransform` sur le clip assemblé. Le recadrage supplémentaire est fixé à 4 % de zoom et l'amplitude des corrections est limitée. Si `vidstab` est absent du FFmpeg, la stabilisation est ignorée avec un message et le rendu continue.
- **Sous-titres** : seul le mot prononcé passe en jaune, selon les horodatages Whisper. Les groupes visent au moins 0,6 s de lecture, dans la limite du texte affichable et sans déborder sur le groupe suivant ni sur la fin du clip. Les sous-titres restent au-dessus des commandes mobiles ; les groupes très courts ne sont pas animés.
- **Gameplay sans webcam** : choisis **Montage normal → Optimisé gameplay**. Le jeu reste visible en entier sur un fond flouté dans le cadre vertical. Le plan automatique garde un passage continu, de l'action jusqu'à sa réaction, au lieu de sauter chaque silence. Whisper détecte la langue de la voix ; les sous-titres restent dans cette langue, sans traduction automatique.
- **Réaction streamer** : sélectionne le mode **Gaming**, ajuste le cadrage de la webcam dans l'aperçu, puis choisis ce style. La webcam prend la moitié haute et les sous-titres courts s'affichent juste sous la séparation. Les zooms et mèmes restent ceux du plan de montage. En montage normal, le style conserve le plein écran et affiche ses sous-titres en bas.

## Utilisation en ligne de commande

```powershell
$env:ENHANCEMENT_PRESET = "social"   # cinematic, gaming, social, dynamic, streamer_reaction ; vide = désactivé
python main.py
```

## Code

- `video_enhancements.py` : presets et constructeurs de filtres.
- `main.py` : `ENHANCEMENT_PRESET`, appliqué dans `render_clip_with_ffmpeg`.
- `desktop_app.py` : liste « Style visuel ».
- Tests : `tests\test_render_quality.py` (rendus FFmpeg réels pour chaque style).

## Non inclus

Export 4K/HEVC : le cadre vertical est produit en 1080x1920 ; un 4K serait un simple agrandissement sans gain de qualité réel.
