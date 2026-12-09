"""
Intégration optionnelle des améliorations vidéo dans OnaVideoMaker
Ne modifie pas le code existant - utilisation optionnelle via GUI ou API
"""

import sys
from pathlib import Path

# Try-except pour gracieusement ignorer les améliorations si le module n'existe pas
try:
    from video_enhancements import (
        ADVANCED_CRF_PROFILES,
        COLOR_GRADING_PRESETS,
        SPECIAL_EFFECTS,
        ANIMATED_SUBTITLE_STYLES,
        QUICK_UPGRADE_PRESETS,
        merge_enhancement_config,
        get_enhancement_summary,
        build_color_grading_filter,
        build_stabilization_filter,
        build_animated_subtitle_ass,
    )
    ENHANCEMENTS_AVAILABLE = True
except ImportError:
    ENHANCEMENTS_AVAILABLE = False


def get_available_enhancements() -> dict:
    """Retourne un dict des améliorations disponibles"""
    if not ENHANCEMENTS_AVAILABLE:
        return {
            "available": False,
            "reason": "Module video_enhancements.py non trouvé"
        }

    return {
        "available": True,
        "profiles": {
            "4k_support": "HEVC/H.264 4K export",
            "color_grading": f"{len(COLOR_GRADING_PRESETS)} presets (cinematic, vibrant, etc.)",
            "video_stabilization": "Motion stabilisation (vidstab)",
            "special_effects": f"{len(SPECIAL_EFFECTS)} effects (glitch, zoom, etc.)",
            "animated_subtitles": f"{len(ANIMATED_SUBTITLE_STYLES)} animations",
        },
        "quick_presets": list(QUICK_UPGRADE_PRESETS.keys()),
    }


def apply_enhancements_to_config(base_profile: str, enhancement_name: str = None) -> dict:
    """
    Applique un preset d'améliorations à une config existante
    Retourne la config modifiée (sans casser l'original)

    Usage:
        config = apply_enhancements_to_config("balanced", "cinematic")
        # config aura les améliorations cinematic appliquées
    """
    if not ENHANCEMENTS_AVAILABLE:
        # Fallback gracieux si les améliorations ne sont pas disponibles
        import main
        return main.CRF_PROFILES.get(base_profile, main.CRF_PROFILES["balanced"]).copy()

    if enhancement_name and enhancement_name in QUICK_UPGRADE_PRESETS:
        preset = QUICK_UPGRADE_PRESETS[enhancement_name]
        return merge_enhancement_config(base_profile, preset)

    # Pas d'amélioration spécifiée, retourner le profil de base
    import main
    return main.CRF_PROFILES.get(base_profile, main.CRF_PROFILES["balanced"]).copy()


def build_ffmpeg_filter_from_enhancements(config: dict) -> str:
    """
    Construit une chaîne de filtres FFmpeg à partir de la config d'améliorations
    À utiliser dans les commandes FFmpeg existantes

    Usage:
        filters = build_ffmpeg_filter_from_enhancements(config)
        ffmpeg_cmd.extend(["-vf", filters])
    """
    if not ENHANCEMENTS_AVAILABLE or not config:
        return ""

    filters = []

    # Color grading
    if "color_grading" in config and config["color_grading"]:
        color_filter = build_color_grading_filter(config["color_grading"])
        if color_filter:
            filters.append(color_filter)

    # Stabilisation
    if config.get("stabilization"):
        stab_filter = build_stabilization_filter(enable=True)
        if stab_filter:
            filters.append(stab_filter)

    # Effets spéciaux (simplifié)
    # Note: Les effets complexes nécessitent des modifications plus importantes à FFmpeg

    return ",".join(filters) if filters else ""


def get_enhancement_description(preset_name: str) -> str:
    """Retourne une description lisible du preset d'améliorations"""
    if not ENHANCEMENTS_AVAILABLE or preset_name not in QUICK_UPGRADE_PRESETS:
        return ""

    config = QUICK_UPGRADE_PRESETS[preset_name]
    return get_enhancement_summary(config)


def list_all_enhancements() -> dict:
    """Liste toutes les améliorations disponibles en détail"""
    if not ENHANCEMENTS_AVAILABLE:
        return {"available": False}

    return {
        "available": True,
        "color_grading_presets": {
            name: preset["desc"] for name, preset in COLOR_GRADING_PRESETS.items()
        },
        "special_effects": {
            name: effect["desc"] for name, effect in SPECIAL_EFFECTS.items()
        },
        "subtitle_animations": {
            name: style["desc"] for name, style in ANIMATED_SUBTITLE_STYLES.items()
        },
        "quick_upgrade_presets": {
            name: preset["desc"] for name, preset in QUICK_UPGRADE_PRESETS.items()
        },
        "advanced_profiles": {
            name: profile["desc"] for name, profile in ADVANCED_CRF_PROFILES.items()
        },
    }


# Pour usage direct dans main.py si souhaité
def wrap_render_command_with_enhancements(ffmpeg_cmd: list[str], config: dict) -> list[str]:
    """
    Enveloppe une commande FFmpeg existante avec les filtres d'amélioration
    Retourne la commande modifiée
    """
    if not ENHANCEMENTS_AVAILABLE:
        return ffmpeg_cmd

    filters = build_ffmpeg_filter_from_enhancements(config)
    if not filters:
        return ffmpeg_cmd

    # Chercher et remplacer ou ajouter les filtres vidéo
    cmd = ffmpeg_cmd.copy()
    try:
        vf_index = cmd.index("-vf")
        # Fusionner avec les filtres existants
        cmd[vf_index + 1] = f"{cmd[vf_index + 1]},{filters}"
    except ValueError:
        # Pas de -vf existant, en ajouter
        cmd.extend(["-vf", filters])

    return cmd


if __name__ == "__main__":
    # Test/démo
    if sys.stdout is None:
        sys.stdout = open(1, 'w', encoding='utf-8', closefd=False)

    print("=" * 70)
    print("INTÉGRATION AMÉLIORATIONS VIDÉO - OnaVideoMaker")
    print("=" * 70)

    enhancements = get_available_enhancements()
    print(f"\nStatut: {'✅ Disponible' if enhancements.get('available') else '⚠️  Non disponible'}")

    if enhancements.get("available"):
        print("\nFonctionnalités:")
        for key, desc in enhancements.get("profiles", {}).items():
            print(f"  • {key}: {desc}")

        print("\nPresets rapides disponibles:")
        for preset in enhancements.get("quick_presets", []):
            print(f"  • {preset}")

        print("\n" + "=" * 70)
        print("Exemple d'utilisation:")
        print('  config = apply_enhancements_to_config("balanced", "cinematic")')
        print('  print(get_enhancement_description("cinematic"))')
        print("=" * 70)

        # Afficher les détails complets
        all_enhancements = list_all_enhancements()
        print("\n🎨 Color Grading Presets:")
        for name, desc in all_enhancements.get("color_grading_presets", {}).items():
            print(f"    {name}: {desc}")

        print("\n✨ Effets Spéciaux:")
        for name, desc in all_enhancements.get("special_effects", {}).items():
            print(f"    {name}: {desc}")

        print("\n📝 Animations Sous-titres:")
        for name, desc in all_enhancements.get("subtitle_animations", {}).items():
            print(f"    {name}: {desc}")
