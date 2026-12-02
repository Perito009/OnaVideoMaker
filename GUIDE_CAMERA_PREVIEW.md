# 📖 Guide d'Utilisation - Prévisualisation Caméra v1.0.4

## 🎯 Nouvelle Fonctionnalité: Aperçu Caméra en Temps Réel

### Accès à la Prévisualisation

1. **Lancez l'application OnaVideoMaker**
2. **Localisez la section "Configuration"** sur la gauche
3. **Cherchez le bouton "👁 Prévisualiser la caméra"**
   - Il est situé juste après les 4 paramètres caméra (largeur, hauteur, X, Y)

### Ajustement des Paramètres Caméra

La section de configuration contient 4 champs numérotés:

| Paramètre | Plage | Défaut | Description |
|-----------|-------|--------|-------------|
| **Webcam largeur** | 0-1920 | 360 | Largeur de votre caméra en pixels |
| **Webcam hauteur** | 0-1080 | 270 | Hauteur de votre caméra en pixels |
| **Webcam X** | 0-1920 | 1540 | Position horizontale (coin sup-gauche) |
| **Webcam Y** | 0-1080 | 20 | Position verticale (coin sup-gauche) |

### Utilisation Pas à Pas

#### Méthode 1: Avec l'Aperçu Interactif

```
1. Modifiez "Webcam largeur" (ex: 320)
   → L'aperçu se met à jour automatiquement si ouvert
   
2. Modifiez "Webcam hauteur" (ex: 240)
   → Vous voyez la boîte changer de taille

3. Modifiez "Webcam X" (ex: 1600)
   → La boîte se déplace horizontalement

4. Modifiez "Webcam Y" (ex: 100)
   → La boîte se déplace verticalement

5. Cliquez sur "👁 Prévisualiser la caméra"
   → Fenêtre s'ouvre avec l'aperçu complet
```

#### Méthode 2: Aperçu en Continu

```
1. Ouvrez d'abord la fenêtre "👁 Prévisualiser la caméra"
2. Gardez-la ouverte
3. Ajustez les 4 paramètres dans la main window
4. L'aperçu se met à jour AUTOMATIQUEMENT
   → Vous voyez en temps réel l'effet des changements!
5. Fermez quand satisfait
```

### Comprendre l'Aperçu Visuel

La fenêtre de prévisualisation affiche:

```
┌─────────────────────────────────┐
│                                 │
│    VIDÉO 1920x1080             │
│    (fond noir)                  │
│                                 │
│         ┌──────────┐            │
│         │ CAMÉRA  │ ← Boîte blanche
│         │ (ici)   │ ← Contour vert
│         └──────────┘            │
│                                 │
│    + Cadre vert = limite cam     │
│                                 │
└─────────────────────────────────┘

Coordonnées Affichées:
- Position X,Y (coin supérieur gauche)
- Taille: Largeur x Hauteur
- Échelle: 1 pixel vidéo = ~0.31 pixels à l'écran
```

### Exemples de Configuration

#### Configuration Par Défaut (Haut-Droit)
```
Webcam largeur:  360
Webcam hauteur:  270
Webcam X:        1540  ← Très à droite
Webcam Y:        20    ← Haut
```
**Résultat:** Caméra dans le coin supérieur droit

#### Configuration Centrée
```
Webcam largeur:  480
Webcam hauteur:  360
Webcam X:        720   ← Centre horizontal
Webcam Y:        360   ← Centre vertical
```
**Résultat:** Caméra au centre de la vidéo

#### Configuration Plein Écran
```
Webcam largeur:  1920  ← Largeur max
Webcam hauteur:  1080  ← Hauteur max
Webcam X:        0     ← Coin sup-gauche
Webcam Y:        0     ← Coin sup-gauche
```
**Résultat:** Caméra remplit toute la vidéo

### Conseils et Bonnes Pratiques

✅ **À FAIRE:**
- Testez différentes positions avec l'aperçu ouvert
- Laissez de la marge pour les sous-titres (généralement bas de l'écran)
- Vérifiez qu'il n'y a pas d'overlap avec le gameplay principal
- Utilisez des dimensions carrées ou proches (360x270, 480x360, etc.)

❌ **À ÉVITER:**
- Mettre la caméra en dehors de la vidéo (X > 1920 ou Y > 1080)
- Caméra trop petite (< 100x100) = difficile à voir
- Caméra trop grande (> 800x600) = cache trop de contenu
- Oublier d'appliquer les changements avant de lancer le montage

### Validation Avant Montage

Avant de cliquer sur "Lancer les agents IA et monter les clips":

1. ✓ Ouvrez l'aperçu caméra
2. ✓ Vérifiez que la position vous convient
3. ✓ Vérifiez qu'elle ne cache pas le gameplay principal
4. ✓ Fermez l'aperçu
5. ✓ Lancez le montage

### Aperçu Technique

La prévisualisation utilise:
- **Canvas:** 600x450 pixels (ratio 4:3)
- **Représentation vidéo:** 1920x1080 pixels (ratio 16:9)
- **Échelle:** Réduite proportionnellement pour l'affichage
- **Couleurs:**
  - Fond: Noir (#000000)
  - Caméra: Blanc (#ffffff)
  - Bordure: Vert fluo (#00ff00)

### Dépannage

**L'aperçu ne se met pas à jour?**
- Fermez et rouvrez la fenêtre
- Vérifiez que vous modifiez bien les spinbox

**L'aperçu est trop petit/grand?**
- Cela est normal, c'est une échelle réduite
- Les valeurs réelles sont appliquées dans la vidéo

**La caméra cache mon contenu?**
- Utilisez l'aperçu pour repositionner
- Ajustez jusqu'à satisfaction

---

**Besoin d'aide?** Consultez le [CHANGELOG_v1.0.4.md](./CHANGELOG_v1.0.4.md)
