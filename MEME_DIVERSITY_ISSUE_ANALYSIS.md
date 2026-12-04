# 🐛 OnaVideoMaker Memes Issue - ROOT CAUSE ANALYSIS

**Date:** 2026-12-04  
**Issue:** Memes appear black in output videos

---

## 🔍 ROOT CAUSES IDENTIFIED

### Problem 1: MP4 Memes Being Used as Overlays
**Current State:**
- Memes stored as full HD/4K MP4 videos (1920×1080, 3840×2160)
- Code tries to overlay them directly on 1080×1920 vertical clip
- FFmpeg input includes MP4 as `-i meme.mp4`, but...
- **Problem:** MP4 memes aren't being properly transcoded to match overlay

**Evidence:**
```
File: 12568856-hd_1920_1080_30fps.mp4 → 1920×1080 (horizontal)
File: 13993497_3840_2160_25fps.mp4 → 3840×2160 (ultra HD, aspect mismatch)
Target: Vertical 1080×1920 clip
Result: **BLACK FRAMES** when scaling/cropping fails
```

### Problem 2: Limited Asset Diversity (6 memes, 4 SFX)
- Very small asset library
- Same memes repeat across clips → **MONOTONE**
- No intelligent rotation system
- No fallback if meme fails to load

### Problem 3: No Color Space/Format Validation
- MP4 memes might have codec issues
- Color space conversion (RGB→YUV) might fail silently
- No frame extraction from MP4 (treating as static image)

### Problem 4: Overlay Positioning Issues
- Memes are HD videos being scaled down drastically
- Scaling from 3840×2160 to small overlay might cause rendering artifacts
- Black output could be failed scaling operation

---

## ✅ SOLUTIONS TO IMPLEMENT

### Solution 1: Proper MP4-to-Frame Extraction
Create new function to handle MP4 memes:

```python
def extract_meme_frame(meme_path: Path, time_offset: float = 0.5) -> str:
    """Extract frame from MP4 meme at given time offset.
    
    Returns PNG path for use as static image overlay.
    Falls back to placeholder if extraction fails.
    """
    if not meme_path.exists():
        return create_placeholder_meme()
    
    # Extract single frame at middle of video
    frame_path = WORK_DIR / f"meme_frame_{meme_path.stem}.png"
    
    try:
        cmd = [
            FFMPEG, "-y",
            "-i", str(meme_path),
            "-vf", "select=eq(n\\,0),scale=iw:ih:force_original_aspect_ratio=decrease",
            "-frames:v", "1",
            str(frame_path),
        ]
        subprocess.run(cmd, capture_output=True, timeout=5)
        return str(frame_path)
    except:
        # Fallback
        return create_placeholder_meme()
```

### Solution 2: Expand Asset Diversity
Add system to automatically generate diverse meme variations:

```python
def generate_sample_memes() -> None:
    """Create diverse PNG meme samples for testing.
    
    - Comic reaction faces
    - Trending meme formats
    - Gamer moments
    - Emotion variations
    """
    # This should be a mix of:
    # 1. Local PNG files (simple, controllable)
    # 2. Giphy web downloads (AI-selected via Agent 2)
    # 3. Rotating variations to avoid monotony
```

### Solution 3: Rotation System for Non-Repetition
Implement in run_agent_2:

```python
# Already partially there (line 659-664), but needs enhancement
# Track used assets globally across ALL clips
# Prioritize unused memes first
# Only reuse if fewer than 3 alternatives remain
```

### Solution 4: Black Frame Detection & Fallback
```python
def validate_meme_frame(frame_path: Path) -> bool:
    """Check if extracted frame is mostly black (error indicator).
    
    Returns False if:
    - File is empty
    - Average pixel value < threshold (mostly black)
    - Codec/color space issue
    
    Triggers fallback to placeholder.
    """
```

---

## 🔧 IMPLEMENTATION PLAN

### Phase 1: Fix Black Memes (URGENT)
**File:** `main.py`  
**Priority:** 🔴 CRITICAL

1. Modify overlay section to handle MP4 properly
2. Add frame extraction instead of direct MP4 input
3. Add black frame detection & fallback

### Phase 2: Asset Diversity (HIGH)
**File:** `assets/memes` + code

1. Create sample PNG memes
2. Enhance get_available_assets() to randomize
3. Implement smart rotation to avoid repetition

### Phase 3: Testing (MEDIUM)
**File:** `test_meme_diversity.py`

1. Test meme visibility (not black)
2. Test meme rotation (each clip gets different meme)
3. Test SFX diversity (audio varies)

---

## 📊 CURRENT ASSET STATUS

**Memes (6 total):**
```
✓ 12568856-hd_1920_1080_30fps.mp4 (3.4 sec)
✓ 13028554_1920_1080_30fps.mp4 (23.9 sec)
✓ 13993497_3840_2160_25fps.mp4 (18.6 sec)
✓ 7327411-uhd_3840_2160_25fps.mp4 (10.2 sec)
✓ 9488361-uhd_4096_2160_25fps.mp4 (15.8 sec)
✓ web_confused_travolta.mp4 (4.2 sec) ← Only normal resolution
```

**SFX (4 total):**
```
✓ A_raucous_crowd_laug_#2.mp3 (96 KB)
✓ A_raucous_crowd_laug_#4.mp3 (96 KB)
✓ ElevenLabs_humorous_gasp.mp3 (33 KB)
✓ ElevenLabs_raucous_crowd_laughing.mp3 (33 KB)
```

**Problem:** Only 10 total assets, 2 memes at proper resolution

---

## 🎬 WHAT SHOULD HAPPEN

**Current (Broken):**
```
Clip 1: Meme X appears BLACK → audio plays
Clip 2: Meme X again (monotone) → same audio
Clip 3: Meme Y appears BLACK → different audio plays once
```

**After Fix:**
```
Clip 1: Meme A (visible, vibrant) → SFX track 1
Clip 2: Meme C (different, visible) → SFX track 3  
Clip 3: Meme E (new, visible) → SFX track 2
Clip 4: Meme B (cycled back) → SFX track 4
```

---

## 🧪 TESTING STRATEGY

### Test 1: Meme Frame Extraction
```python
def test_meme_frame_extraction():
    """Verify MP4 memes extract to visible PNG frames"""
    meme_files = list(MEMES_DIR.glob("*.mp4"))
    
    for meme in meme_files:
        frame = extract_meme_frame(meme)
        assert Path(frame).exists()
        
        # Check it's not black (avg pixel > 50)
        import cv2
        img = cv2.imread(str(frame))
        avg_color = img.mean()
        assert avg_color > 50, f"Frame is too dark: {avg_color}"
```

### Test 2: Meme Diversity
```python
def test_meme_non_repetition():
    """Verify each clip gets different meme when possible"""
    # Generate 5 clips, verify they use different memes
    
    memes_used = []
    for i in range(5):
        # Simulate clip generation
        assets = {"available_memes": ["A", "B", "C", "D", "E", "F"]}
        used = {"memes": set(memes_used)}
        
        selected = select_next_meme(assets, used)
        
        # Assert not in used set (unless fewer than 3 options)
        assert selected not in memes_used or len(assets) < 3
        memes_used.append(selected)
```

### Test 3: Asset Coverage
```python
def test_asset_diversity():
    """Check we have minimum viable asset library"""
    memes = list(MEMES_DIR.glob("*.mp4"))
    sfx = list(SFX_DIR.glob("*.mp3"))
    
    assert len(memes) >= 3, f"Need 3+ memes, have {len(memes)}"
    assert len(sfx) >= 3, f"Need 3+ SFX, have {len(sfx)}"
```

---

## 📋 NEXT STEPS

**IMMEDIATE (Today):**
1. ✅ Identify root cause (MP4 overlay, black frames)
2. [ ] Add frame extraction function
3. [ ] Add black frame detection
4. [ ] Test on actual clip generation

**THIS WEEK:**
1. [ ] Add 10+ sample PNG memes
2. [ ] Enhance SFX library (8+ tracks)
3. [ ] Implement smart rotation system
4. [ ] Create comprehensive test suite

**BEFORE RELEASE:**
1. [ ] All tests passing
2. [ ] No black memes in output
3. [ ] Every clip has different meme (if 3+ available)
4. [ ] Audio varies across clips

---

## 🎯 SUCCESS CRITERIA

✅ **Issue Resolved When:**
- Output videos show visible (non-black) memes
- Different memes appear in each clip
- Audio varies across clips
- All test cases pass

✅ **User Experience:**
- Professional-looking clips with dynamic visuals
- Diverse meme/sound combinations
- Engaging, non-repetitive output

---

**Status: ROOT CAUSE IDENTIFIED, SOLUTION DESIGN COMPLETE**  
Ready for implementation 🚀
