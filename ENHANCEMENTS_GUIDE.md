# Styles visuels (optionnels)

Disponible dans l'application : **Mode de montage → Style visuel**. Par défaut « Aucun » : le rendu reste identique aux versions précédentes.

| Style | Étalonnage | Effet | Sous-titres | Stabilisation |
|---|---|---|---|---|
| Rendu cinéma (`cinematic`) | Cinéma | Éclat lumineux chaud | Fondu | Oui |
| Optimisé gameplay (`gaming`) | Froid | Glitch RVB bref | Pop | Non |
| TikTok/Instagram (`social`) | Vif | Flou de mouvement léger | Glissé par le bas | Non |
| Dynamique (`dynamic`) | Vif | Zoom lent | Rebond | Non |

## Détails

- **Étalonnage** : `curves` + `eq` (+ `colorbalance` pour chaud/froid), appliqué au cadre vertical avant les mèmes, qui gardent leurs couleurs.
- **Effets** : filtres FFmpeg réels (`rgbashift`, `zoompan`, `tmix`, `drawbox`). Le zoom lent force 30 images/s sur le clip.
- **Stabilisation** : deux passes `vidstabdetect` / `vidstabtransform` sur le clip assemblé. Si `vidstab` est absent du FFmpeg, elle est ignorée avec un message et le rendu continue.
- **Sous-titres animés** : balises ASS ajoutées aux sous-titres existants (`\fad`, `\t`, `\move`).

## Utilisation en ligne de commande

```powershell
$env:ENHANCEMENT_PRESET = "social"   # cinematic, gaming, social, dynamic ; vide = désactivé
python main.py
```

## Code

- `video_enhancements.py` : presets et constructeurs de filtres.
- `main.py` : `ENHANCEMENT_PRESET`, appliqué dans `render_clip_with_ffmpeg`.
- `desktop_app.py` : liste « Style visuel ».
- Tests : `tests\test_render_quality.py` (rendus FFmpeg réels pour chaque style).

## Non inclus

Export 4K/HEVC : le cadre vertical est produit en 1080x1920 ; un 4K serait un simple agrandissement sans gain de qualité réel.
