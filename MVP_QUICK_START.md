# MVP Implementation Plan - Quick Start

## 1. Crossfade Transitions (2 heures)

**Fichier:** main.py, fonction `render_clip_with_ffmpeg()`  
**Ligne:** ~740

```python
# Ajouter crossfade_duration = 0.3
# Entre chaque segment concat, appliquer xfade filter

# Simple: pour 2 segments
cmd = [
    "ffmpeg", "-y",
    "-i", str(part1),
    "-i", str(part2),
    "-filter_complex", "[0:v][0:a][1:v][1:a]xfade=transition=fade:duration=0.3[v][a]",
    "-map", "[v]", "-map", "[a]",
    ...
]
```

---

## 2. Quality Slider (1 heure)

**Fichier:** desktop_app.py, fonction `MainWindow.__init__()`  
**Après ligne:** ~335 (après configuration Whisper)

```python
# Ajouter QComboBox pour qualité
self.quality = QComboBox()
self.quality.addItems(["Draft (Rapide)", "Normal", "High", "Ultra"])
form.addRow("Qualité Rendu", self.quality)

# Mapping qualité -> CRF + preset
self.quality_map = {
    "Draft (Rapide)": {"crf": 28, "preset": "ultrafast"},
    "Normal": {"crf": 23, "preset": "fast"},
    "High": {"crf": 20, "preset": "medium"},
    "Ultra": {"crf": 18, "preset": "slow"},
}
```

**Fichier:** main.py, fonction `render_clip_with_ffmpeg()`  
**Modifier les FFmpeg calls:**

```python
# Passer quality_params au lieu de CRF=20 fixe
quality = quality_map.get(cfg.get("quality", "Normal"))
"-crf", str(quality["crf"]),
"-preset", quality["preset"],
```

---

## 3. Sous-titres Avancés (2-3 heures)

**Fichier:** main.py, fonction `build_ass_subtitles()`  
**Ligne:** ~600

```python
# Ajouter style avec couleur
header = """
[V4+ Styles]
Style: Default,Arial,72,&H00FFFFFF,&H0000FFFF,&H00000000,&HFF000000,...
Style: Highlight,Arial,72,&H0000FF00,&H0000FFFF,&H00000000,&HFF000000,...
"""

# Alterner styles par section
# Chaque 3-4 mots: change de couleur (vert -> jaune -> bleu)
colors = [
    "&H00FFFFFF",  # Blanc
    "&H0000FF00",  # Vert
    "&H0000FFFF",  # Jaune
    "&H00FF0000",  # Bleu
]
```

---

## Timeline Implémentation

**Day 1:** Crossfade transitions (2h)  
**Day 2:** Quality slider (1h)  
**Day 3:** Sous-titres avancés (2-3h)  
**Total:** 5-6h de code = ~ 1 jour de travail

---

## Après Implémentation

```bash
1. Test chaque feature
2. Build: .\build.ps1
3. Test l'exe
4. Commit + Push
5. Release v1.1 MVP
```

---

**Prêt pour commencer? 🚀**

