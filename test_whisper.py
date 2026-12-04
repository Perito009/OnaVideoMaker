#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Test exact du chargement Whisper comme dans l'application."""
import os
import sys
import time
from pathlib import Path

# Import the main pipeline module
sys.path.insert(0, str(Path(__file__).parent))
import main as pipeline

def test_whisper_loading():
    """Test loading Whisper exactly as the app does."""
    print("=" * 70)
    print("TEST: Chargement Whisper (comme dans l'application)")
    print("=" * 70)
    print()

    # Create a dummy video file for testing
    test_video = Path.home() / "Desktop" / "test_video.mp4"

    # Check if we have a test video
    if not test_video.exists():
        print(f"INFO: Pas de fichier test {test_video}")
        print("      Verification du chargement du modele uniquement...")

        # Just test model loading
        try:
            print("\n[1] Test chargement modele 'small' (CPU)...")
            from faster_whisper import WhisperModel
            model = WhisperModel(
                "small",
                device="cpu",
                compute_type="int8",
                cpu_threads=4
            )
            print("    SUCCESS: Modele small charge")
        except Exception as e:
            print(f"    FAILED: {e}")
            return False
    else:
        print(f"Test video trouvee: {test_video}")
        try:
            print("\n[1] Test transcription avec pipeline.transcribe_video...")
            words = pipeline.transcribe_video(test_video, "small", "cpu", 4)
            print(f"    SUCCESS: {len(words)} mots transcrits")
        except Exception as e:
            print(f"    FAILED: {e}")
            import traceback
            traceback.print_exc()
            return False

    print("\n" + "=" * 70)
    print("TEST TERMINE")
    print("=" * 70)
    return True

if __name__ == "__main__":
    success = test_whisper_loading()
    sys.exit(0 if success else 1)
