# 🎬 Guide des Améliorations Vidéo - OnaVideoMaker v1.5.0+

## 📋 Résumé des 5 Améliorations Majeures

### 1. ✅ Support 4K (H.264 & HEVC)
- **Anciennement**: Limité à 1080p Full HD
- **Maintenant**: Résolutions 1080p, 2K, et 4K
- **Profils disponibles**:
  - `4k_hevc`: HEVC codec (meilleure compression, moderne)
  - `4k_h264`: H.264 codec (compatibilité universelle)
- **Usage**: 
  ```python
  config = apply_enhancements_to_config("maximum", "ultra_cinema")
  # Produit du 4K cinéma avec HEVC
  ```

### 2. 🎨 Color Grading Avancé
- **5 presets professionnels**:
  - **cinematic**: Courbes de contraste cinéma, saturation +10%
  - **vibrant**: Saturé et dynamique (TikTok/Instagram optimal)
  - **warm**: Teinte chaude 3500K (streamers, cozy)
  - **cool**: Teinte froide 7000K (gaming, moderne)
  - **noir**: Noir & blanc cinéma haute contrast

- **Contrôles**:
  - Curves (courbes tonales)
  - Saturation (0.5 - 2.0)
  - Brightness & Contrast
  - Color temperature

### 3. 🎬 Stabilisation Vidéo
- **Utilisation**: Idéal pour vidéos gameplay tremblotantes
- **Algorithme**: vidstab (détection motion + correction)
- **Paramètres**: smoothing (1-100), accuracy (1-30)
- **Impact CPU**: +30-50% temps de rendu

### 4. ✨ Effets Spéciaux
- **glitch**: Corruption vidéo légère, cyberpunk vibes
- **cinematic_zoom**: Zoom lent progressif (cinéma)
- **motion_blur**: Flou de mouvement (dynamisme)
- **light_leak**: Effet light leak cinéma

### 5. 📝 Sous-titres Animés
- **4 animations incluses**:
  - `fade_in`: Disparition progressive douce
  - `pop`: Apparition avec bounce (énergique)
  - `slide_bottom`: Glissé par le bas
  - `wave`: Ondulation (effet moderne)

---

## 🚀 Démarrage Rapide

### Installation
```bash
# Aucune installation requise!
# Copiez video_enhancements.py et enhancement_integration.py
# dans le dossier OnaVideoMaker
```

### Utilisation Simple (GUI)
*À implémenter dans le prochain release avec onglet "Améliorations"*

### Utilisation Programmatique
```python
from enhancement_integration import (
    apply_enhancements_to_config,
    get_enhancement_description,
    list_all_enhancements
)

# 1. Lister les améliorations disponibles
print(list_all_enhancements())

# 2. Appliquer un preset
config = apply_enhancements_to_config("balanced", "cinematic")
# Retourne : config balanced + color grading cinéma

# 3. Afficher la description
print(get_enhancement_description("cinematic"))
# Output: Rendu cinéma automatique avec tous les détails

# 4. Utiliser la config dans un rendu personnalisé
export_config = apply_enhancements_to_config("maximum", "ultra_cinema")
# Production 4K cinéma haute qualité
```

---

## 🎯 Presets Rapides Recommandés

### Pour Monteurs de Contenu Gaming
```python
config = apply_enhancements_to_config("balanced", "gaming")
# ✅ Stabilisation vidéo
# ✅ Color grading cool (gaming)
# ✅ Effets glitch + zoom cinématique
# ✅ Sous-titres pop énergiques
# ✅ 1080p optimal (pas ralentissement)
```

### Pour Contenus TikTok/Instagram
```python
config = apply_enhancements_to_config("balanced", "social")
# ✅ Color grading vibrant (couleurs pop)
# ✅ Motion blur (dynamisme)
# ✅ Sous-titres slide (moderne)
# ✅ Résolution 1080p rapide
```

### Pour Production Cinéma 4K
```python
config = apply_enhancements_to_config("maximum", "ultra_cinema")
# ✅ 4K HEVC compression top tier
# ✅ Color grading cinématique pro
# ✅ Stabilisation vidéo
# ✅ Motion blur + light leak
# ✅ Sous-titres wave (cinéma)
# ⚠️ Rendu 2-3x plus lent
```

### Pour Streamers/Créators
```python
config = apply_enhancements_to_config("balanced", "cinematic")
# ✅ Color grading cinéma (pro look)
# ✅ Stabilisation (smooth camera)
# ✅ Effets motion blur + light leak
# ✅ Sous-titres fade_in lisibles
```

---

## 🔧 Configuration Personnalisée Avancée

### Créer un Preset Personnalisé
```python
from video_enhancements import save_enhancement_preset

custom_config = {
    "color_grading": "warm",
    "special_effects": ["motion_blur", "light_leak"],
    "animated_subs": "pop",
    "stabilization": True,
    "output_resolution": "1080p",
}

# Sauvegarder le preset
save_enhancement_preset("my_cinematic", custom_config)
```

### Charger un Preset Personnalisé
```python
from video_enhancements import load_enhancement_preset

custom = load_enhancement_preset("my_cinematic")
config = apply_enhancements_to_config("balanced", custom)
```

---

## 📊 Impact Performance

| Feature | Impact CPU | Impact Stockage | Impact Temps |
|---------|-----------|-----------------|-------------|
| Color Grading | +5% | -5% (meilleure compression) | +2s par minute |
| Stabilisation | +35% | Neutre | +45s par minute |
| Effets Spéciaux | +10% | Neutre | +3s par minute |
| Sous-titres Animés | Négligeable | Neutre | +1s par minute |
| 4K Output | +50% (CPU) | +300% (fichiers 3-4x plus gros) | +3-5x plus lent |

---

## ⚙️ Paramètres Avancés (Pour Développeurs)

### FFmpeg Filters Générés
```bash
# Example: Cinematic + Stabilisation
ffmpeg -i input.mp4 \
  -vf "curves=0/0 0.5/0.48 1/1,eq=saturation=1.1:contrast=1.15:brightness=-0.05,vidstabtransform=smoothing=10:optzoom=1" \
  output.mp4
```

### ASS Subtitle Animations (Custom)
```python
from video_enhancements import build_animated_subtitle_ass

# Créer un sous-titre avec animation wave
sub_line = build_animated_subtitle_ass(
    text="Moment INCROYABLE!",
    start_time=5.0,
    end_time=7.0,
    animation_style="wave",
    width=1920,
    height=1080
)
# Retourne: "Dialogue: 0,0:00:05.00,0:00:07.00,Animated,,0,0,0,,\t(...wave animation tags...)Moment INCROYABLE!"
```

---

## ✨ Feuille de Route (Prochains Releases)

- [ ] **v1.5.0**: Intégration GUI - onglet "Améliorations"
- [ ] **v1.5.1**: Support LUT (Look-Up Tables) custom
- [ ] **v1.6.0**: Dithering automatique + noise reduction
- [ ] **v1.6.1**: Support AV1 codec (meilleure compression 4K)
- [ ] **v1.7.0**: Green screen / keying avancé
- [ ] **v1.7.1**: Transitions cinématiques personnalisées

---

## 🐛 Dépannage

### Q: Les améliorations ralentissent beaucoup le rendu
**A**: C'est normal. Voici l'ordre de priorité :
1. Désactiver `stabilization` (impact le plus important)
2. Réduire `color_grading` (utiliser des presets simples)
3. Réduire la résolution (1080p vs 4K)
4. Utiliser le preset `fast` au lieu de `maximum`

### Q: Les couleurs changent bizarrement
**A**: Vérifiez que votre source vidéo n'a pas de color space exotique. Utilisez le preset `vibrant` si trop washed-out.

### Q: La stabilisation crée des distorsions
**A**: Réduire le paramètre `smoothing` (essayer 5-8 au lieu de 10).

---

## 📝 Licence & Crédits

Améliorations vidéo développées pour OnaVideoMaker v1.4+
Basé sur FFmpeg, libvideostab, et filtres vidéo standards
Compatible H.264 et HEVC (si disponible dans votre FFmpeg)

---

## 🤝 Contribution

Les contributions sont bienvenues! Pour ajouter un nouveau preset de color grading :

1. Éditez `COLOR_GRADING_PRESETS` dans `video_enhancements.py`
2. Testez avec `python video_enhancements.py`
3. Soumettez via pull request

Exemple:
```python
"desert_sunset": {
    "curves": "0/0 0.3/0.1 0.7/0.8 1/1",
    "saturation": 1.4,
    "contrast": 1.2,
    "color_temp": "4000K",
    "desc": "Coucher de soleil désert (Instagram)"
},
```
