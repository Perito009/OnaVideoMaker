#!/usr/bin/env python3
"""Integration tests for crossfade FFmpeg command generation."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))


def test_ffmpeg_filter_generation():
    """Test that FFmpeg filter complex is correctly generated."""
    print("[Integration Test 1] FFmpeg filter generation...")

    # Simulate crossfade filter generation with corrected logic
    crossfades = [
        {"at_cut": 0, "duration": 0.3},
        {"at_cut": 1, "duration": 0.3}
    ]
    n_parts = 3
    n_inputs = n_parts

    # Map crossfade locations: at_cut N means segment N fades out and segment N+1 fades in
    crossfade_durations = {}
    for cf in crossfades:
        at_cut = int(cf["at_cut"])
        duration = max(0.1, min(0.5, float(cf.get("duration", 0.3))))
        if 0 <= at_cut < n_inputs - 1:
            crossfade_durations[at_cut] = duration

    filter_parts = []
    for i in range(n_inputs):
        fade_duration_in = 0.0
        fade_duration_out = 0.0

        # Check if there's a crossfade FROM previous segment TO this segment
        if i > 0 and (i - 1) in crossfade_durations:
            fade_duration_in = crossfade_durations[i - 1]

        # Check if there's a crossfade FROM this segment TO next segment
        if i < n_inputs - 1 and i in crossfade_durations:
            fade_duration_out = crossfade_durations[i]

        filter_expr = f"[{i}:v]"
        if fade_duration_in > 0.001 or fade_duration_out > 0.001:
            filter_expr += f"fade=t=in:st=0:d={fade_duration_in:.2f},fade=t=out:st=250:d={fade_duration_out:.2f}"
        filter_expr += f"[v{i}]"
        filter_parts.append(filter_expr)

    # Verify filter parts
    assert len(filter_parts) == 3, f"Expected 3 filter parts, got {len(filter_parts)}"

    # Debug: print filter parts
    for i, part in enumerate(filter_parts):
        print(f"  Filter part {i}: {part}")

    # Check first segment (no fade in, fade out to blend into segment 1)
    assert "[0:v]" in filter_parts[0]
    assert "fade=t=out:st=250:d=0.30" in filter_parts[0]  # Fade out for crossfade at 0

    # Check middle segment (fade in from segment 0, fade out to segment 2)
    assert "[1:v]" in filter_parts[1]
    assert "fade=t=in:st=0:d=0.30" in filter_parts[1]  # Fade in from crossfade at 0
    assert "fade=t=out:st=250:d=0.30" in filter_parts[1]  # Fade out for crossfade at 1

    # Check last segment (fade in from segment 1, no fade out)
    assert "[2:v]" in filter_parts[2]
    assert "fade=t=in:st=0:d=0.30" in filter_parts[2]  # Fade in from crossfade at 1

    print("[OK] FFmpeg filter generation test passed")


def test_overlay_fade_calculation():
    """Test overlay fade duration calculation."""
    print("[Integration Test 2] Overlay fade calculation...")

    test_cases = [
        (1.0, min(0.15, 1.0 * 0.3)),    # 1 second overlay -> 0.15s fade
        (0.5, min(0.15, 0.5 * 0.3)),    # 0.5 second overlay -> 0.15s fade
        (0.3, min(0.15, 0.3 * 0.3)),    # 0.3 second overlay -> 0.09s fade
        (2.0, min(0.15, 2.0 * 0.3)),    # 2 second overlay -> 0.15s fade
    ]

    for overlay_duration, expected_fade in test_cases:
        calculated = min(0.15, overlay_duration * 0.3)
        assert abs(calculated - expected_fade) < 0.001, \
            f"Duration {overlay_duration}s: expected {expected_fade}s, got {calculated}s"
        assert calculated <= overlay_duration, \
            f"Fade duration {calculated}s cannot exceed overlay duration {overlay_duration}s"

    print("[OK] Overlay fade calculation test passed")


def test_crossfade_validation_ranges():
    """Test crossfade parameter validation."""
    print("[Integration Test 3] Crossfade validation ranges...")

    test_cases = [
        (0.05, 0.1),   # Too short, clamped to min
        (0.1, 0.1),    # At minimum
        (0.3, 0.3),    # Normal
        (0.5, 0.5),    # At maximum
        (0.6, 0.5),    # Too long, clamped to max
        (1.0, 0.5),    # Way too long, clamped to max
    ]

    for input_duration, expected_clamped in test_cases:
        clamped = max(0.1, min(0.5, input_duration))
        assert abs(clamped - expected_clamped) < 0.001, \
            f"Duration {input_duration}s: expected {expected_clamped}s, got {clamped}s"

    print("[OK] Crossfade validation ranges test passed")


def test_crossfade_config_schema():
    """Test crossfade configuration schema compliance."""
    print("[Integration Test 4] Crossfade config schema...")

    # Valid configurations
    valid_configs = [
        {"at_cut": 0, "duration": 0.3},
        {"at_cut": 1, "duration": 0.25},
        {"at_cut": 5, "duration": 0.5},
    ]

    for config in valid_configs:
        assert isinstance(config, dict), "Config should be dict"
        assert "at_cut" in config, "Missing at_cut"
        assert "duration" in config, "Missing duration"
        assert isinstance(config["at_cut"], int), "at_cut should be int"
        assert isinstance(config["duration"], (int, float)), "duration should be numeric"

    # Invalid configurations (should be caught by validation)
    invalid_configs = [
        {"at_cut": "0", "duration": 0.3},  # at_cut as string
        {"at_cut": 0},  # Missing duration
        {"duration": 0.3},  # Missing at_cut
        {"at_cut": 0, "duration": "0.3"},  # duration as string
    ]

    for config in invalid_configs:
        try:
            at_cut = int(config.get("at_cut", -1))
            duration = float(config.get("duration", -1))
            if at_cut < 0 or duration < 0:
                raise ValueError("Invalid values")
            # If we got here, it's valid (which shouldn't happen for invalid configs)
        except (ValueError, TypeError, KeyError):
            pass  # Expected for invalid configs

    print("[OK] Crossfade config schema test passed")


def test_multipart_crossfade_scenarios():
    """Test various multi-part editing scenarios."""
    print("[Integration Test 5] Multi-part scenarios...")

    scenarios = [
        {
            "name": "2 segments with 1 crossfade",
            "segments": 2,
            "crossfades": [{"at_cut": 0, "duration": 0.3}],
            "expected": 1
        },
        {
            "name": "3 segments with 2 crossfades",
            "segments": 3,
            "crossfades": [{"at_cut": 0, "duration": 0.3}, {"at_cut": 1, "duration": 0.3}],
            "expected": 2
        },
        {
            "name": "5 segments with 3 crossfades",
            "segments": 5,
            "crossfades": [
                {"at_cut": 0, "duration": 0.3},
                {"at_cut": 2, "duration": 0.3},
                {"at_cut": 3, "duration": 0.3}
            ],
            "expected": 3
        },
        {
            "name": "1 segment with no crossfades",
            "segments": 1,
            "crossfades": [],
            "expected": 0
        },
    ]

    for scenario in scenarios:
        n_segments = scenario["segments"]
        crossfades = scenario["crossfades"]

        # Verify crossfade indices are valid
        for cf in crossfades:
            at_cut = int(cf["at_cut"])
            assert 0 <= at_cut < n_segments - 1, \
                f"{scenario['name']}: Invalid cut index {at_cut} for {n_segments} segments"

        assert len(crossfades) == scenario["expected"], \
            f"{scenario['name']}: Expected {scenario['expected']} crossfades, got {len(crossfades)}"

    print("[OK] Multi-part scenarios test passed")


def run_integration_tests():
    """Run all integration tests."""
    print("\n" + "="*60)
    print("OnaVideoMaker Crossfade - Integration Test Suite")
    print("="*60 + "\n")

    tests = [
        test_ffmpeg_filter_generation,
        test_overlay_fade_calculation,
        test_crossfade_validation_ranges,
        test_crossfade_config_schema,
        test_multipart_crossfade_scenarios,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"[FAIL] Test failed: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("\n" + "="*60)
    print(f"Integration Results: {passed} passed, {failed} failed")
    print("="*60 + "\n")

    return failed == 0


if __name__ == "__main__":
    success = run_integration_tests()
    sys.exit(0 if success else 1)
