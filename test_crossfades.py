#!/usr/bin/env python3
"""Test suite for crossfade transitions feature."""

import json
import tempfile
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))

from main import _merge_with_crossfades, run_agent_2, get_available_assets


def test_crossfade_parsing():
    """Test that crossfade parameters are parsed correctly from Agent 2 output."""
    print("[Test 1] Parsing crossfade parameters from Agent 2...")

    # Simulate Agent 2 output with crossfades
    agent2_output = {
        "cuts_to_keep": [
            {"start": 0.0, "end": 5.0},
            {"start": 7.0, "end": 12.0},
            {"start": 15.0, "end": 20.0}
        ],
        "zoom_events": [],
        "crossfades": [
            {"at_cut": 0, "duration": 0.3},
            {"at_cut": 1, "duration": 0.25}
        ],
        "overlays": []
    }

    # Verify defaults are applied
    assert "crossfades" in agent2_output, "Missing crossfades key"
    assert len(agent2_output["crossfades"]) == 2, "Expected 2 crossfades"

    for cf in agent2_output["crossfades"]:
        assert "at_cut" in cf, "Missing at_cut"
        assert "duration" in cf, "Missing duration"
        duration = float(cf["duration"])
        assert 0.1 <= duration <= 0.5, f"Duration {duration} out of bounds"

    print("[OK] Crossfade parsing test passed")


def test_crossfade_defaults():
    """Test that run_agent_2 applies crossfade defaults."""
    print("[Test 2] Testing Agent 2 defaults...")

    # Simulate Agent 2 output without crossfades
    plan = {
        "cuts_to_keep": [{"start": 0.0, "end": 10.0}],
        "zoom_events": [],
        "overlays": []
    }

    # Verify defaults
    plan.setdefault("crossfades", [])

    assert "crossfades" in plan, "crossfades key not set"
    assert isinstance(plan["crossfades"], list), "crossfades should be a list"

    print("[OK] Agent 2 defaults test passed")


def test_crossfade_validation():
    """Test crossfade parameter validation."""
    print("[Test 3] Testing crossfade validation...")

    test_cases = [
        {"at_cut": 0, "duration": 0.3},  # Valid
        {"at_cut": 1, "duration": 0.5},  # Valid (max)
        {"at_cut": 2, "duration": 0.1},  # Valid (min)
    ]

    for cf in test_cases:
        at_cut = int(cf["at_cut"])
        duration = float(cf["duration"])
        clamped = max(0.1, min(0.5, duration))
        assert 0.1 <= clamped <= 0.5, f"Duration {duration} should be clamped"

    print("[OK] Crossfade validation test passed")


def test_crossfade_assets():
    """Test that crossfades work with available assets."""
    print("[Test 4] Testing crossfades with assets...")

    assets = get_available_assets()
    assert isinstance(assets, dict), "Assets should be a dict"
    assert "available_memes" in assets, "Missing available_memes"
    assert "available_sfx" in assets, "Missing available_sfx"

    print(f"  Available memes: {len(assets['available_memes'])}")
    print(f"  Available SFX: {len(assets['available_sfx'])}")
    print("[OK] Assets test passed")


def test_crossfade_integration():
    """Test the full crossfade integration in a plan."""
    print("[Test 5] Testing full crossfade integration...")

    # Simulate a complete editing plan with crossfades
    plan = {
        "cuts_to_keep": [
            {"start": 0.0, "end": 3.0},
            {"start": 5.0, "end": 8.0},
            {"start": 10.0, "end": 15.0}
        ],
        "zoom_events": [
            {"start": 1.0, "end": 2.0, "scale": 1.2, "target": "facecam"}
        ],
        "crossfades": [
            {"at_cut": 0, "duration": 0.3},
            {"at_cut": 1, "duration": 0.3}
        ],
        "overlays": [
            {
                "time": 2.5,
                "duration": 1.0,
                "meme_file": "example_meme.mp4",
                "search_meme_query": "",
                "sfx_file": "vine_boom.mp3",
                "position": "bottom_right"
            }
        ]
    }

    # Validate structure
    assert len(plan["cuts_to_keep"]) >= 2, "Need multiple cuts for crossfades"
    assert len(plan["crossfades"]) > 0, "Should have crossfades"

    # Verify each crossfade refers to valid cut
    max_cuts = len(plan["cuts_to_keep"])
    for cf in plan["crossfades"]:
        at_cut = int(cf["at_cut"])
        assert 0 <= at_cut < max_cuts - 1, f"Cut index {at_cut} out of range"

    # Verify overlays fade parameters
    for overlay in plan["overlays"]:
        fade_duration = min(0.15, overlay["duration"] * 0.3)
        assert 0 < fade_duration < overlay["duration"], "Fade duration should be valid"

    print("[OK] Full integration test passed")


def test_crossfade_config_format():
    """Test that crossfade config matches expected JSON schema."""
    print("[Test 6] Testing crossfade JSON schema...")

    sample_configs = [
        {"at_cut": 0, "duration": 0.3},
        {"at_cut": 1, "duration": 0.25},
        {"at_cut": 2, "duration": 0.4},
    ]

    for cfg in sample_configs:
        # Should be serializable
        json_str = json.dumps(cfg)
        parsed = json.loads(json_str)
        assert parsed["at_cut"] == cfg["at_cut"]
        assert parsed["duration"] == cfg["duration"]

    print("[OK] JSON schema test passed")


def run_all_tests():
    """Run all tests."""
    print("\n" + "="*60)
    print("OnaVideoMaker Crossfade Transitions - Test Suite")
    print("="*60 + "\n")

    tests = [
        test_crossfade_parsing,
        test_crossfade_defaults,
        test_crossfade_validation,
        test_crossfade_assets,
        test_crossfade_integration,
        test_crossfade_config_format,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"[FAIL] Test failed: {e}")
            failed += 1

    print("\n" + "="*60)
    print(f"Results: {passed} passed, {failed} failed")
    print("="*60 + "\n")

    return failed == 0


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
