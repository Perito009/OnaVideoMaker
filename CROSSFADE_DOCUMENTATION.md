# Crossfade Transitions Feature Documentation

## Overview

The Crossfade Transitions feature adds smooth fade transitions between video segments during the editing process. This creates a more professional and polished output compared to hard cuts.

## Features Implemented

### 1. **Crossfade Between Jump-Cut Segments**
   - Automatically applies fade-in/fade-out transitions between consecutive video segments
   - Configurable fade duration (0.1 - 0.5 seconds)
   - Smooth blending instead of hard cuts

### 2. **Overlay Crossfades**
   - Memes and overlays now fade in at the start and fade out at the end
   - Duration: ~15% of the overlay duration or maximum 0.15 seconds
   - Provides smooth appearance and disappearance of effects

### 3. **Agent 2 Integration**
   - Agent 2 (the editing AI) now generates crossfade parameters
   - Specifies which cut should have a crossfade and its duration
   - Format: `{"at_cut": 0, "duration": 0.3}`

## Technical Implementation

### New Components

#### 1. `_merge_with_crossfades()` Function
```python
def _merge_with_crossfades(
    part_files: list[Path],
    output_path: Path,
    crossfades: list[dict],
    expected_duration: float
) -> None:
```
- Merges video segments with fade transitions
- Uses FFmpeg's `fade` filter for smooth transitions
- Handles audio mixing separately from video

#### 2. Agent 2 System Prompt Update
- Now includes crossfade instructions
- Expects output format with "crossfades" key
- Validates crossfade parameters (duration 0.1-0.5s)

#### 3. FFmpeg Filter Graph
Implements:
- Fade in/out for each segment
- Concat filter to combine segments
- Overlay fade filters for meme appearances

### FFmpeg Filters Used

1. **fade filter**: Creates fade transitions
   - `fade=t=in:st=0:d=0.3` - Fade in
   - `fade=t=out:st=250:d=0.3` - Fade out

2. **concat filter**: Combines video and audio streams
   - Maintains synchronization
   - Handles multiple segments

3. **overlay filter**: Applies crossfades to memes
   - Fade in/out effects on overlays
   - Maintains positioning during fades

## Usage

### For Clips with Multiple Segments

1. Agent 2 analyzes the edit plan and generates crossfade entries:
```json
{
  "cuts_to_keep": [
    {"start": 0.0, "end": 5.0},
    {"start": 7.0, "end": 12.0},
    {"start": 15.0, "end": 20.0}
  ],
  "crossfades": [
    {"at_cut": 0, "duration": 0.3},
    {"at_cut": 1, "duration": 0.3}
  ],
  "overlays": [...],
  "zoom_events": [...]
}
```

2. The rendering pipeline automatically:
   - Detects the crossfade entries
   - Applies fade transitions between segments
   - Applies fade in/out to overlays
   - Outputs a smooth, professional video

### Single Segment Clips

Clips with a single segment (no jump cuts) automatically:
- Skip the `_merge_with_crossfades()` function
- Use standard concatenation
- Still get overlay fade effects

## Parameters

### Crossfade Configuration

- **at_cut** (integer): Index of the cut where crossfade should be applied (0-based)
  - `at_cut=0`: Crossfade between segment 0 and 1
  - `at_cut=1`: Crossfade between segment 1 and 2

- **duration** (float): Length of fade transition in seconds
  - Minimum: 0.1s
  - Maximum: 0.5s
  - Recommended: 0.2 - 0.4s

### Overlay Fade Configuration

- **fade_duration** = min(0.15, overlay_duration * 0.3)
- Automatically calculated based on overlay duration
- Never longer than 150ms or 30% of overlay duration

## Performance Considerations

1. **FFmpeg Processing**: Crossfades require re-encoding
   - Additional processing time: ~10-20% per crossfade
   - File size remains similar to non-crossfaded version

2. **Memory Usage**: 
   - Multiple segments loaded simultaneously
   - Recommended minimum 4GB RAM for high-resolution content

3. **Optimal Settings**:
   - Duration: 0.3s (sweet spot between smooth and fast processing)
   - For fast edits: 0.2s crossfades
   - For slow transitions: 0.4-0.5s crossfades

## Validation Rules

1. **Cut Index Validation**
   - Must be between 0 and (number_of_segments - 2)
   - Invalid indices are silently skipped

2. **Duration Clamping**
   - Values < 0.1s are clamped to 0.1s
   - Values > 0.5s are clamped to 0.5s

3. **Segment Requirements**
   - Minimum 2 segments required for crossfades
   - Single segment clips use standard rendering

## Testing

Run the test suite to verify functionality:

```bash
python test_crossfades.py
```

Tests include:
- Parameter parsing
- Default value application
- Duration validation
- Asset integration
- JSON schema compliance
- Full integration scenarios

## Example Output

### Before Crossfades
- Hard cuts between segments
- Abrupt visual transitions
- Less polished appearance

### After Crossfades
- Smooth fade transitions between segments
- Professional visual continuity
- More engaging viewer experience
- Overlay memes fade elegantly in and out

## Troubleshooting

### FFmpeg Error: "xfade not supported"
- Solution: Ensure FFmpeg version >= 4.1
- Fallback: Use fade filter instead (already implemented)

### Crossfades Not Appearing
- Verify: Clip has multiple segments (jump cuts)
- Check: `plan.json` contains crossfades entries
- Debug: Run test suite to validate configuration

### Performance Issues
- Reduce crossfade duration
- Reduce clip quality (CRF value)
- Increase FFmpeg preset speed

## Future Enhancements

1. **Additional Transition Types**
   - Dissolve transitions
   - Wipe transitions
   - Sliding transitions

2. **Dynamic Duration**
   - Automatic duration based on segment length
   - Adaptive transitions for pacing

3. **Audio Crossfades**
   - Fade audio separate from video
   - Cross-mix between segments

## Related Files

- `main.py` - Core implementation
- `test_crossfades.py` - Test suite
- `AGENT_2_SYSTEM_PROMPT` - AI instructions for generating crossfades
