# 🎬 Plan Professionnel - OnaVideoMaker vs OpusClip

**Objectif:** Faire que OnaVideoMaker égale ou dépasse OpusClip en qualité de montage

**Timeline:** 4-6 semaines  
**Complexité:** Haute  
**ROI:** Très Haut (différence de qualité perceptible)

---

## 🎯 Comparaison Détaillée: OpusClip vs OnaVideoMaker

### OpusClip (Leader Actuel)
✅ Transitions smooth (crossfade, blur, zoom)  
✅ Animations fluides sur overlays  
✅ Sous-titres colorés avec arrière-plan  
✅ Recadrage optimal automatique  
✅ Zoom ken burns smooth  
✅ Effets transition (bounce, swing)  
✅ Music scoring (auto-detect beats)  
✅ Color grading (auto-enhance)  
✅ Vignette effect  
✅ Speed ramping (slow-mo, speed-up)  

### OnaVideoMaker (État Actuel)
✅ Format vertical natif  
✅ Chat analysis  
✅ Sous-titres automatiques  
✅ Multi-LLM support  
❌ Transitions basiques (jump-cuts)  
❌ Pas d'animations overlays  
❌ Sous-titres styles simples  
❌ Recadrage caméra parfois off-center  
❌ Pas de ken burns effect  
❌ Pas d'effets transition  
❌ Pas de music scoring  
❌ Pas de color grading  
❌ Pas de vignette  
❌ Pas de speed ramping  

---

## 🚀 PHASE 1: TRANSITIONS & EFFETS (Semaine 1-2)

### 1.1 Crossfade Transitions
**Complexité:** Moyenne  
**Temps:** 4-6h  

```ffmpeg
# Entre jump-cuts
-filter_complex "[v0][v1]crossfade=d=0.3:c1=black[out]"
```

**Implémentation:**
- Entre chaque segment de jump-cut
- Durée: 0.3-0.5 secondes
- Direction: fade_to_black (par défaut)

**Code à ajouter dans `render_clip_with_ffmpeg()`:**
```python
# Ajouter crossfade entre segments
def apply_crossfade_between_cuts(cut_files: list[Path], transition_duration: float = 0.3) -> Path:
    """Fusionne les clips avec crossfade au lieu de cut dur."""
    # Réduire fin du clip 1 et début du clip 2
    # Appliquer crossfade filter
    pass
```

---

### 1.2 Zoom Transitions (Ken Burns Effect)
**Complexité:** Haute  
**Temps:** 6-8h  

```ffmpeg
# Pan et zoom smooth
-filter_complex "scale=iw*1.3:ih*1.3,crop=iw:ih:x='(iw-ow)/2+sin(t/2)*10':y='(ih-oh)/2+cos(t/3)*10'"
```

**Implémentation:**
- Zoom smooth entre coupes (Ken Burns)
- Paramètres Agent 2: `"zoom_type": "kenburns"`, `"zoom_direction": "in"/"out"`
- Courbe d'easing: ease_in, ease_out

---

### 1.3 Blur Transitions
**Complexité:** Moyenne  
**Temps:** 3-4h  

```ffmpeg
# Transition via blur
-filter_complex "[v0]format=yuv420p,split[a][b];[a]scale=iw/4:ih/4,scale=iw:ih,boxblur=10[blur];[b][blur]overlay=0:0:enable='between(t,start,end)'[out]"
```

**Implémentation:**
- Blur-out sur dernier frame clip
- Blur-in sur premier frame clip suivant

---

### 1.4 Slide Transitions
**Complexité:** Moyenne  
**Temps:** 4-5h  

```ffmpeg
# Slide left
-filter_complex "[v1]scale=iw:ih[v1s];[v0][v1s]overlay=x='(1-t/d)*iw':y=0:enable='between(t,start,end)'[out]"
```

---

## 🎨 PHASE 2: SOUS-TITRES AVANCÉS (Semaine 2)

### 2.1 Sous-titres avec Arrière-Plan
**Complexité:** Moyenne  
**Temps:** 4-5h  

**Format ASS Amélioré:**
```ass
[V4+ Styles]
Style: Highlight,Arial,72,&H00FFFFFF,&H0000FFFF,&H00000000,&HFF000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,120,1
Style: Shadow,Arial,72,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,120,1
```

**Améliorations:**
- BackColour avec alpha (transparence)
- Outline augmenté pour lisibilité
- Alternative: style "highlight" vs "shadow"
- Couleurs varient par section

---

### 2.2 Karaoke Effect sur Sous-titres
**Complexité:** Haute  
**Temps:** 6-8h  

```ass
# Chaque mot change de couleur quand prononcé
Dialogue: 0,0:00:00.00,0:00:02.00,Karaoke,,0,0,0,,{\c&H00FF00&}Bonjour{\c&H0000FF&} tout {\c&HFF0000&}le monde
```

**Implémentation:**
- Parser les timestamps de chaque mot
- Générer styles ASS pour chaque mot
- Appliquer couleur de transition dynamique

---

### 2.3 Sous-titres avec Animation (Bounce/Pop)
**Complexité:** Très Haute  
**Temps:** 8-10h  

```python
# Générer sous-titres avec animations ASS
# Style avec \t (transform) pour animations
{\t(0,500,\fscx150\fscy150)}Wow{\t(500,1000,\fscx100\fscy100)}
```

---

## 🎥 PHASE 3: RECADRAGE INTELLIGENT (Semaine 3)

### 3.1 Face Detection avec YOLOv5
**Complexité:** Très Haute  
**Temps:** 8-12h  

```python
# Remplacer detect_facecam() par YOLOv5
import torch
from yolov5 import YOLOv5

model = YOLOv5('yolov5s-face')
results = model.predict('video.mp4')

# Pour chaque frame: détecter visage
# Calculer bounding box optimal
# Appliquer zoom/crop pour centrer visage
```

**Avantages:**
- Recadrage centré sur visage (au lieu de coin)
- Adaptatif par frame (zoom peut suivre visage)
- Meilleure composition

---

### 3.2 Keyframe-based Zoom Follow
**Complexité:** Haute  
**Temps:** 6-8h  

```python
# Générer keyframes pour suivre visage
# Entre chaque keyframe: interpolation smooth
zoom_keyframes = [
    {"frame": 0, "scale": 1.0, "x": 100, "y": 50},
    {"frame": 100, "scale": 1.2, "x": 110, "y": 60},
    {"frame": 200, "scale": 1.0, "x": 100, "y": 50},
]
# Générer filtres FFmpeg avec interpolation
```

---

## 🎵 PHASE 4: MUSIQUE & BEATS (Semaine 3-4)

### 4.1 Auto-Detect Beats (Optional)
**Complexité:** Très Haute  
**Temps:** 10-12h  

```python
# Détecter beats dans audio
import librosa

y, sr = librosa.load('audio.wav')
onset_frames = librosa.onset.onset_detect(y=y, sr=sr)
onset_times = librosa.frames_to_time(onset_frames, sr=sr)

# Générer cuts/zooms aligned avec beats
```

**Optionnel:** Très complexe, peu de ROI pour MVP

---

### 4.2 Music Library Integration
**Complexité:** Moyenne  
**Temps:** 4-6h  

```python
# Intégrer musique de fond
# Options:
# 1. Freepik Sounds API (license-free)
# 2. Local music library
# 3. Mood detection → suggest music

# Mélanger:
# - Voix originale (100%)
# - Musique (20-30%)
# - SFX (varies)
```

---

## 🌈 PHASE 5: COLOR GRADING & EFFECTS (Semaine 4)

### 5.1 Auto Color Enhance
**Complexité:** Moyenne  
**Temps:** 4-6h  

```ffmpeg
# Auto contrast enhancement
-filter_complex "eq=brightness=0.1:contrast=1.2:saturation=1.1"

# Ou utiliser curves
-filter_complex "curves=master='(0,0)(256,256)'"
```

**Paramètres:**
- Saturation +10%
- Contrast +15%
- Brightness auto-adjust

---

### 5.2 Vignette Effect
**Complexité:** Basse  
**Temps:** 2-3h  

```ffmpeg
-filter_complex "vignette=angle=PI/4:mode=NB:ratio=2:scale=0.9"
```

**Implémentation:**
- Ajouter vignette subtle (10-15%)
- Rendre la vidéo plus "cinematic"

---

### 5.3 Film Grain (Optionnel)
**Complexité:** Basse  
**Temps:** 2-3h  

```ffmpeg
-filter_complex "noise=c0s=10:c1s=10"
```

---

## ⚡ PHASE 6: PERFORMANCE & UX (Semaine 4-5)

### 6.1 Preview Mode
**Complexité:** Moyenne  
**Temps:** 4-6h  

```python
# Générer preview basse-résolution avant render complet
# Resolution: 50% (540x960 au lieu de 1080x1920)
# Quality: CRF=28 (au lieu de 20)
# Temps: ~1-2 minutes (au lieu de 10-15 minutes)

# User peut:
# - Vérifier montage
# - Ajuster paramètres
# - Puis render haute-qualité
```

---

### 6.2 Multi-threaded Rendering
**Complexité:** Très Haute  
**Temps:** 8-10h  

```python
# Rendre plusieurs clips en parallèle
# Utiliser tous les CPU cores

from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(max_workers=4) as executor:
    for clip in clips:
        executor.submit(render_clip, clip)
```

---

### 6.3 Caching & Incremental Rendering
**Complexité:** Haute  
**Temps:** 6-8h  

```python
# Cache:
# - Transcription (déjà fait ✓)
# - Chat analysis
# - LLM responses
# - Intermediate clips

# Incremental:
# - Render une partie, pas tout
# - Reprendre depuis dernier checkpoint
```

---

## 📋 PHASE 7: INTERFACE & CONFIG (Semaine 5)

### 7.1 Quality Slider
**Complexité:** Basse  
**Temps:** 2h  

```python
# Ajouter QSlider pour qualité output
# Draft (CRF=28, 2 min)
# Normal (CRF=23, 5 min) ← Default
# High (CRF=20, 10 min)
# Ultra (CRF=18, 20 min)
```

---

### 7.2 Effects Settings Dialog
**Complexité:** Moyenne  
**Temps:** 4-6h  

```python
# User peut configurer:
# ✓ Transition type (crossfade, blur, slide, etc.)
# ✓ Transition duration (0.1-1.0s)
# ✓ Vignette intensity (0-100%)
# ✓ Color grading preset (None, Warm, Cool, Cinematic)
# ✓ Music volume (0-100%)
# ✓ Subtitle style (Simple, Highlight, Karaoke)
```

---

### 7.3 Preset Templates
**Complexité:** Moyenne  
**Temps:** 4h  

```python
# Prédéfinis:
# 1. "Casual" - Transitions simples, musique légère
# 2. "Professional" - Smooth, grading, effects
# 3. "Gaming" - Dynamique, speed ramping, intense
# 4. "Cinematic" - Ken burns, vignette, color grade
# 5. "Educational" - Clair, lisible, minimal effects
```

---

## 🎁 BONUS: Advanced Features

### B1. Speed Ramping
**Complexité:** Moyenne  
**Temps:** 4-5h  

```ffmpeg
# Slow-mo sur moments clés
-filter_complex "setpts=PTS*2"  # 50% speed (slow)
-filter_complex "setpts=PTS*0.5"  # 200% speed (fast)
```

---

### B2. Dynamic Zoom Follow
**Complexité:** Très Haute  
**Temps:** 10-12h  

```python
# Zoom qui suit les objets/visages en mouvement
# Utilise optical flow ou tracking
```

---

### B3. Text-to-Speech Narration
**Complexité:** Moyenne  
**Temps:** 4-6h  

```python
# Générer voix off automatique
# Options: ElevenLabs, Google TTS, AWS Polly
```

---

## 📊 TIMELINE RECOMMANDÉE

```
Semaine 1: Transitions & Crossfade (Phase 1.1 + 1.2)
Semaine 2: Sous-titres avancés + Zoom Transitions (Phase 2 + 1.3)
Semaine 3: Recadrage YOLOv5 + Music (Phase 3 + 4)
Semaine 4: Color Grading + UI Config (Phase 5 + 7.1-7.2)
Semaine 5: Polish + Presets (Phase 7.3 + tests)
Semaine 6: Buffer pour bug fixes + optimisations

TOTAL: 4-6 semaines, ~300-400 heures dev
```

---

## 🎯 MVP MINIMAL (2 semaines - 60h)

Pour être **immédiatement compétitif** avec OpusClip:

### Semaine 1
- ✅ Crossfade transitions (4h)
- ✅ Sous-titres avec background (5h)
- ✅ Vignette effect (2h)
- ✅ Color enhance auto (4h)
- ✅ Quality slider (2h)
- **Total: 17h**

### Semaine 2
- ✅ YOLOv5 face detection (10h)
- ✅ Zoom ken burns smooth (8h)
- ✅ Effects settings dialog (6h)
- ✅ Presets templates (4h)
- ✅ Testing + polish (8h)
- **Total: 36h**

**TOTAL MVP: 53h ≈ 1.5 semaine (1 dev)**

---

## 💰 ROI Analysis

### Investment
- Dev time: 300-400 hours (~€15-20k)
- Or: MVP only 50-60 hours (~€3-5k)

### Returns
- OpusClip-level quality
- Professional-grade output
- 10-50x more competitive
- Can command premium pricing
- Faster user adoption

### Success Metrics
- Video quality score: +90% (vs current)
- User satisfaction: +80%
- Time to render: -20% (caching)
- Feature parity with OpusClip

---

## 🚀 START IMMEDIATELY

### Today (High Priority)
1. ✅ Implement Crossfade transitions
2. ✅ Implement Vignette effect
3. ✅ Auto color enhance

### This Week
4. ✅ Subtitle improvements (background, karaoke)
5. ✅ Quality slider UI
6. ✅ YOLOv5 face detection (start)

### Next Week
7. ✅ Ken Burns zoom
8. ✅ Effects config dialog
9. ✅ Music library integration

---

<div align="center">

## 🎬 OnaVideoMaker Professional Edition

**Goal:** Match or exceed OpusClip quality

**Timeline:** 4-6 weeks  
**MVP:** 1-2 weeks  
**Complexity:** High  
**Result:** Industry-leading short-form video editing

**Let's make it happen! 🚀**

</div>

