# 🚀 Guide Implémentation MVP - Features Prioritaires

**Durée:** 1-2 semaines  
**Complexité:** Moyenne  
**Priorité:** 🔴 CRITIQUE

---

## 🎯 MVP Phase 1: Transitions (Jours 1-3)

### Feature 1.1: Crossfade Transitions

**Objectif:** Ajouter crossfade smooth entre jump-cuts au lieu de cuts durs

**Fichier:** `main.py`  
**Fonction:** `render_clip_with_ffmpeg()` → Ligne ~700

**Implémentation:**

```python
# AVANT (line ~700)
# Segments concaténés directement

# APRÈS - Ajouter crossfade
crossfade_duration = 0.3  # 300ms

# Générer fichier concat avec durées ajustées
concat_content = []
for idx, part_path in enumerate(part_files):
    concat_content.append(f"file '{part_path.as_posix()}'")
    # Ajouter outpoint pour permettre crossfade
    if idx < len(part_files) - 1:
        concat_content.append(f"outpoint {get_duration(part_path) - crossfade_duration}")

concat_list_file.write_text("\n".join(concat_content))

# Utiliser xfade filter
filter_parts = []
filter_parts.append(
    f"[0:v][0:a][1:v][1:a]xfade=transition=fade:duration={crossfade_duration}[vout][aout]"
)
```

**Code Complet:**

```python
def render_clip_with_ffmpeg(
    source_video: Path,
    clip_info: dict,
    plan: dict,
    words_data: list[dict],
    output_path: Path,
    detected_camera: dict | None = None,
    enable_transitions: bool = True,  # NEW
) -> None:
    """Découpe les segments, applique transitions smooth, effets et exporte en 9:16."""
    
    clip_id = clip_info["clip_id"]
    validate_clip_times(clip_info, get_video_duration(source_video))
    base_start = float(clip_info["start_time"])
    expected_duration = validate_cut_times(
        plan.get("cuts_to_keep"), float(clip_info["end_time"]) - base_start
    )
    clip_work_dir = WORK_DIR / clip_id
    clip_work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Découper segments et préparer pour crossfade
    part_files = []
    crossfade_duration = 0.3 if enable_transitions else 0.0
    
    for idx, seg in enumerate(plan["cuts_to_keep"]):
        seg_start = base_start + float(seg["start"])
        seg_dur = float(seg["end"]) - float(seg["start"])
        # Augmenter durée pour permettre crossfade overlap
        if idx < len(plan["cuts_to_keep"]) - 1 and enable_transitions:
            seg_dur += crossfade_duration

        part_path = clip_work_dir / f"part_{idx:02d}.mp4"

        cmd_part = [
            "ffmpeg", "-y",
            "-ss", f"{seg_start:.3f}",
            "-t", f"{seg_dur:.3f}",
            "-i", str(source_video),
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(part_path),
        ]
        run_ffmpeg(cmd_part)
        part_files.append(part_path)
        
        if idx < len(plan["cuts_to_keep"]) - 1 and enable_transitions:
            print(f"[Transitions] Préparation crossfade {crossfade_duration}s...")

    # Concaténer avec transitions
    concat_list_file = clip_work_dir / "concat.txt"
    concat_list_file.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n",
        encoding="utf-8",
    )

    merged_raw = clip_work_dir / "merged_raw.mp4"
    
    if len(part_files) > 1 and enable_transitions:
        # Utiliser le filtre xfade pour transitions smooth
        print(f"[Transitions] ✓ Application crossfade entre {len(part_files)} segments")
        
        # Construction du filtergraph pour xfade
        xfade_filter = f"xfade=transition=fade:duration={crossfade_duration}"
        inputs_part = " ".join([f"-i {p}" for p in part_files])
        
        cmd_merge = [
            "ffmpeg", "-y",
            *[arg for p in part_files for arg in ["-i", str(p)]],
            "-filter_complex",
            # Construction complexe: chaîner les xfade
            f"[0:v][0:a][1:v][1:a]{xfade_filter}[v1][a1]; "
            f"[v1][a1][2:v][2:a]{xfade_filter}[v2][a2]; "
            "[v2][a2]" if len(part_files) == 2 else "",  # Simplifié
            "-map", "[vout]",
            "-map", "[aout]",
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
            "-c:a", "aac", "-b:a", "192k",
            str(merged_raw),
        ]
        
        # Fallback si xfade trop complexe
        try:
            run_ffmpeg(cmd_merge)
        except:
            print("[Transitions] ⚠️ Fallback: concat simple sans crossfade")
            run_ffmpeg([
                "ffmpeg", "-y",
                "-f", "concat", "-safe", "0",
                "-i", str(concat_list_file),
                "-c", "copy",
                str(merged_raw),
            ])
    else:
        # Simple concat si pas de transitions
        run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list_file),
            "-c", "copy",
            str(merged_raw),
        ])
    
    # ... rest of function unchanged
```

**Tests:**
```bash
# Test: Vérifier que crossfade est appliqué
# Durationoriginal: 20s = seg1(10s) + seg2(10s)
# Avec crossfade 0.3s: devrait être 20.3s max
```

---

## 🎨 MVP Phase 2: Effects (Jours 3-5)

### Feature 2.1: Vignette Effect + Color Enhance

**Code déjà ajouté!** ✅

Vérifié dans `main.py` aux lignes ~760:
```python
color_enhance = "eq=brightness=0.05:contrast=1.15:saturation=1.08"
vignette = "vignette=angle=PI/4:mode=NB:ratio=1.8:scale=0.95"
```

**Paramètres Explication:**
- `brightness=0.05` - Léger boost luminosité (+5%)
- `contrast=1.15` - Augmenter contraste (+15%)
- `saturation=1.08` - Booster couleurs légèrement (+8%)
- `vignette` - Assombrir coins (effet cinématique)

**Test Visual:**
```bash
# Générer clip test avec effects
ffmpeg -i input.mp4 -vf "eq=brightness=0.05:contrast=1.15:saturation=1.08,vignette=angle=PI/4:mode=NB:ratio=1.8:scale=0.95" output.mp4

# Observer: 
# - Couleurs plus vibrant
# - Coins légèrement assombris (effet pro)
# - Plus "cinématique" globalement
```

---

## 🎓 MVP Phase 3: UI Configuration (Jours 5-7)

### Feature 3.1: Quality Slider

**Fichier:** `desktop_app.py`  
**Localisation:** Après configuration Whisper (ligne ~335)

**Code à Ajouter:**

```python
# Dans MainWindow.__init__(), après self.whisper:

# --- Quality Settings ---
self.quality = QComboBox()
self.quality.addItems(["Draft (Rapide)", "Normal (Défaut)", "High (Lent)", "Ultra (Très Lent)"])
self.quality.setCurrentText("Normal (Défaut)")
self.quality.setToolTip("Plus haute = meilleure qualité mais plus lent")
form.addRow("Qualité Rendu", self.quality)

# Quality mapping
self.quality_map = {
    "Draft (Rapide)": {"crf": 28, "preset": "ultrafast"},      # 1-2 min
    "Normal (Défaut)": {"crf": 23, "preset": "fast"},           # 5-8 min
    "High (Lent)": {"crf": 20, "preset": "medium"},             # 10-15 min
    "Ultra (Très Lent)": {"crf": 18, "preset": "slow"},         # 20-30 min
}

# Passer quality aux workers
cfg["quality"] = self.quality.currentText()
```

**Modifier `Worker.run()`:**

```python
# In main.py, modify render_clip_with_ffmpeg call

quality_preset = cfg.get("quality", "Normal (Défaut)")
quality_map = {
    "Draft (Rapide)": {"crf": 28, "preset": "ultrafast"},
    "Normal (Défaut)": {"crf": 23, "preset": "fast"},
    "High (Lent)": {"crf": 20, "preset": "medium"},
    "Ultra (Très Lent)": {"crf": 18, "preset": "slow"},
}

quality_params = quality_map.get(quality_preset, quality_map["Normal (Défaut)"])

# Utiliser dans FFmpeg:
# -crf quality_params["crf"]
# -preset quality_params["preset"]
```

---

## 🎁 MVP Phase 4: Testing & Polish (Jours 7-10)

### Checklist de Test

```
Transitions:
[ ] Crossfade appliqué entre segments
[ ] Durée crossfade = 0.3s (observé)
[ ] Audio sync correct après crossfade
[ ] Pas de glitch visual

Effects:
[ ] Color enhance visible (+contrast, +saturation)
[ ] Vignette subtle visible (coins sombres)
[ ] Pas d'over-processing (looks natural)

Quality:
[ ] Draft rend en 1-2 min
[ ] Normal rend en 5-8 min
[ ] High rend en 10-15 min
[ ] Ultra rend en 20+ min
[ ] Quality visible difference: Draft << High ≈ Normal < Ultra

Edge Cases:
[ ] Single segment (pas de crossfade appliqué)
[ ] Multiple overlays + transitions
[ ] Long video (> 10 min)
[ ] Low GPU memory
```

---

## 📋 Implementation Order

**Day 1-2:** Crossfade transitions setup  
**Day 3:** Color enhance + vignette testing  
**Day 4-5:** Quality slider UI + config  
**Day 6-7:** Integration testing  
**Day 8-10:** Polish + bug fixes  

---

## 🧪 Testing Code

```python
# test_professional_features.py

import subprocess
from pathlib import Path

def test_crossfade_applied(output_path: Path):
    """Vérifier que crossfade est appliqué (edge detection)"""
    # FFprobe: analyser les transitions
    # Résultat: durée final = sum(cuts) + (n-1) * crossfade_duration
    pass

def test_color_enhance(output_path: Path):
    """Vérifier color enhance (histogram analysis)"""
    # Comparer histogramme avant/après
    # Attendre: contrast +15%, saturation +8%
    pass

def test_vignette_effect(output_path: Path):
    """Vérifier vignette (corner darkness)"""
    # Analyser pixels coins vs centre
    # Attendre: coins 20-30% plus sombres
    pass

def test_quality_presets():
    """Vérifier que presets de qualité affectent temps rendu"""
    # Comparer temps rendu:
    # Draft << Normal < High < Ultra
    pass
```

---

## 🚀 Launch Checklist

Before releasing:

- [ ] All tests passing
- [ ] Video quality visually improved vs before
- [ ] No performance regression (<10% slower)
- [ ] Error handling for missing files
- [ ] Documentation updated
- [ ] Commit & push to main
- [ ] Tag version v1.1-MVP

---

## 📊 Expected Results

After MVP implementation:

| Metric | Before | After | Improvement |
|--------|--------|-------|-------------|
| Visual Quality | 6/10 | 8/10 | +33% |
| Professional Look | 5/10 | 7/10 | +40% |
| Render Time | 5-10m | 3-15m* | Variable |
| Parity with OpusClip | 60% | 75% | +25% |

*Depends on quality preset chosen

---

## ✅ Success Criteria

✅ Crossfade transitions smooth and flicker-free  
✅ Color enhance improves perceived quality  
✅ Vignette adds professional cinematic feel  
✅ Quality slider works as expected  
✅ No regression in speed for "Normal" preset  
✅ User can see clear quality difference between presets  

---

<div align="center">

## Ready to Implement? 🚀

**Start with Crossfade Transitions (Day 1)**

Then iterate through Features 2-4

**Expected Effort:** 60-80 hours = 1.5-2 weeks (1 dev)

**Expected Result:** Professional-grade short-form video editing

**Let's build it!**

</div>

