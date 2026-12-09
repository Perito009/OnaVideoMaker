"""
Module d'amélioration vidéo avancée - Optionnel, ne casse pas le code existant
Ajoute : 4K support, color grading, stabilisation, effets spéciaux, sous-titres animés
"""

import os
import sys
import json
from pathlib import Path
from typing import Optional
import subprocess

# Fix encoding sur Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

# Profils d'export avancés avec 4K et HEVC (compatible avec les profils existants)
ADVANCED_CRF_PROFILES = {
    # Existants (inchangés)
    "maximum": {"crf": 16, "preset": "slow", "audio": "256k", "codec": "h264", "res": "1080p", "desc": "Archivage/YouTube (max qualité)"},
    "balanced": {"crf": 20, "preset": "medium", "audio": "192k", "codec": "h264", "res": "1080p", "desc": "TikTok optimal (défaut)"},
    "fast": {"crf": 24, "preset": "faster", "audio": "128k", "codec": "h264", "res": "1080p", "desc": "Web/Mobile (compression max)"},

    # Nouveaux profils 4K (optionnels)
    "4k_hevc": {"crf": 20, "preset": "slow", "audio": "256k", "codec": "hevc", "res": "4k", "desc": "4K HEVC (cinéma, archivage)"},
    "4k_h264": {"crf": 18, "preset": "slow", "audio": "256k", "codec": "h264", "res": "4k", "desc": "4K H.264 (compatible universel)"},
}

# Profils de color grading (LUT basiques simulés)
COLOR_GRADING_PRESETS = {
    "cinematic": {
        "curves": "0/0 0.5/0.48 1/1",  # Courbe de contraste cinéma
        "saturation": 1.1,
        "contrast": 1.15,
        "brightness": -0.05,
        "desc": "Cinéma professionnel"
    },
    "vibrant": {
        "curves": "0/0 0.5/0.52 1/1",
        "saturation": 1.3,
        "contrast": 1.1,
        "brightness": 0.0,
        "desc": "Couleurs vives (TikTok/Instagram)"
    },
    "warm": {
        "curves": "0/0 0.5/0.50 1/1",
        "saturation": 1.05,
        "contrast": 1.08,
        "brightness": 0.05,
        "color_temp": "3500K",  # Teinte chaude
        "desc": "Ambiance chaleureuse"
    },
    "cool": {
        "curves": "0/0.02 0.5/0.50 1/0.98",
        "saturation": 1.1,
        "contrast": 1.12,
        "brightness": -0.02,
        "color_temp": "7000K",  # Teinte froide
        "desc": "Ambiance cool/gaming"
    },
    "noir": {
        "curves": "0/0 0.5/0.45 1/1",
        "saturation": 0.8,
        "contrast": 1.3,
        "brightness": -0.08,
        "desc": "Noir & blanc cinéma"
    },
}

# Profils d'effets spéciaux
SPECIAL_EFFECTS = {
    "glitch": {
        "enable": True,
        "intensity": 0.3,  # 0.0-1.0
        "frequency": 2,  # occurrences par sec
        "desc": "Effet glitch (corruption vidéo légère)"
    },
    "cinematic_zoom": {
        "enable": True,
        "speed": 1.02,  # zoom par seconde
        "max_duration": 2.0,
        "desc": "Zoom cinématique lent"
    },
    "motion_blur": {
        "enable": True,
        "amount": 0.3,
        "desc": "Motion blur pour dynamisme"
    },
    "light_leak": {
        "enable": True,
        "opacity": 0.15,
        "desc": "Light leak effet cinéma"
    },
}

# Configuration de stabilisation vidéo
VIDEO_STABILIZATION = {
    "enable": False,  # Optionnel, désactivé par défaut
    "smoothing": 10,  # 1-100, plus élevé = plus lisse
    "accuracy": 15,  # 1-30, plus élevé = plus précis
    "desc": "Stabilisation vidéo (utile gameplay)"
}

# Configuration sous-titres animés
ANIMATED_SUBTITLE_STYLES = {
    "fade_in": {
        "animation": "fade",
        "duration_ms": 300,
        "desc": "Fade in classique"
    },
    "pop": {
        "animation": "pop",
        "scale_from": 0.8,
        "duration_ms": 150,
        "desc": "Pop/bounce dynamique"
    },
    "slide_bottom": {
        "animation": "slide",
        "slide_from": "bottom",
        "duration_ms": 200,
        "desc": "Glissé par le bas"
    },
    "wave": {
        "animation": "wave",
        "wave_intensity": 0.15,
        "duration_ms": 400,
        "desc": "Effet vague"
    },
}


def get_resolution_config(res_name: str) -> dict:
    """Retourne la config de résolution (1080p, 4k, etc)"""
    configs = {
        "1080p": {"width": 1920, "height": 1080, "bitrate_multiplier": 1.0},
        "4k": {"width": 3840, "height": 2160, "bitrate_multiplier": 2.5},
        "2k": {"width": 2560, "height": 1440, "bitrate_multiplier": 1.5},
    }
    return configs.get(res_name, configs["1080p"])


def build_color_grading_filter(preset: Optional[str] = None, custom_config: Optional[dict] = None) -> str:
    """Construit un filtre FFmpeg pour le color grading"""
    if not preset and not custom_config:
        return ""  # Pas de color grading

    config = COLOR_GRADING_PRESETS.get(preset, {}) if preset else custom_config or {}

    filters = []

    # Curves (contraste tonale)
    if "curves" in config:
        filters.append(f"curves={config['curves']}")

    # Saturation
    if "saturation" in config:
        sat = config["saturation"]
        filters.append(f"eq=saturation={sat}")

    # Brightness/Contrast
    if "brightness" in config or "contrast" in config:
        brightness = config.get("brightness", 0)
        contrast = config.get("contrast", 1)
        filters.append(f"eq=brightness={brightness}:contrast={contrast}")

    # Color temperature (approximation via EQ)
    if "color_temp" in config:
        # Simplifié : teintes chaudes/froides via color channel
        if "3500K" in config["color_temp"]:  # Chaud
            filters.append("colorbalance=rh=0.1")
        elif "7000K" in config["color_temp"]:  # Froid
            filters.append("colorbalance=bh=0.1")

    return ",".join(filters) if filters else ""


def build_stabilization_filter(enable: bool = False, smoothing: int = 10) -> str:
    """Construit le filtre de stabilisation vidéo"""
    if not enable:
        return ""
    # Note: Nécessite libvideostab compilé dans FFmpeg
    # Format simplifié - voir libvideostab pour plus de détails
    return f"vidstabtransform=smoothing={smoothing}:optzoom=1"


def build_special_effects_filter(effect_type: str, params: Optional[dict] = None) -> str:
    """Construit les filtres pour les effets spéciaux"""
    effect = SPECIAL_EFFECTS.get(effect_type, {})
    if not effect.get("enable"):
        return ""

    if effect_type == "glitch":
        # Effet glitch simplifié : corruption de lignes aléatoires
        intensity = params.get("intensity", 0.3) if params else 0.3
        return f"scale=iw:ih,fps=29.97"  # Base, puis ajouter glitch via split complexe

    elif effect_type == "motion_blur":
        amount = params.get("amount", 0.3) if params else 0.3
        return f"boxblur=1:1:enable='if(scene,0,1)'"  # Motion blur basé détection scène

    elif effect_type == "light_leak":
        opacity = params.get("opacity", 0.15) if params else 0.15
        # Superpose une image de light leak avec opacité
        return f"[0:v][lightleak]overlay=W-w-10:H-h-10:alpha={opacity}[out]"

    return ""


def build_animated_subtitle_ass(text: str, start_time: float, end_time: float,
                                animation_style: str = "fade_in", width: int = 1920,
                                height: int = 1080) -> str:
    """Construit une ligne ASS avec animations pour les sous-titres"""

    # Conversion temps en format ASS (H:MM:SS.CC)
    def format_time(seconds):
        h = int(seconds // 3600)
        m = int((seconds % 3600) // 60)
        s = seconds % 60
        return f"{h}:{m:02d}:{s:05.2f}"

    style = ANIMATED_SUBTITLE_STYLES.get(animation_style, ANIMATED_SUBTITLE_STYLES["fade_in"])

    # Construction des tags ASS pour animations
    tags = []

    if style["animation"] == "fade":
        dur_ms = style.get("duration_ms", 300)
        # \fade(alpha_start, alpha_mid, alpha_end, start_ms, end_ms)
        tags.append(f"\\fade(255,0,255,0,{dur_ms})")

    elif style["animation"] == "pop":
        dur_ms = style.get("duration_ms", 150)
        scale_from = style.get("scale_from", 0.8)
        # \t(start, end, scale_param)
        tags.append(f"\\t(0,{dur_ms},\\fscx{int(scale_from*100)},\\fscy{int(scale_from*100)})")

    elif style["animation"] == "slide":
        dur_ms = style.get("duration_ms", 200)
        slide_from = style.get("slide_from", "bottom")
        if slide_from == "bottom":
            tags.append(f"\\t(0,{dur_ms},\\movy={height})")
        elif slide_from == "top":
            tags.append(f"\\t(0,{dur_ms},\\movy=-{height})")

    elif style["animation"] == "wave":
        # Effet vague : oscillation sub-pixel
        intensity = style.get("wave_intensity", 0.15)
        dur_ms = style.get("duration_ms", 400)
        tags.append(f"\\t(0,{dur_ms},\\t(loop=0,\\clip(m{int(intensity*100)}))")

    # Format ASS : Dialogue: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
    start_str = format_time(start_time)
    end_str = format_time(end_time)
    tags_str = "".join(tags)

    return f"Dialogue: 0,{start_str},{end_str},Animated,,0,0,0,,{tags_str}{text}"


def merge_enhancement_config(base_profile: str, enhancements: Optional[dict] = None) -> dict:
    """Fusionne un profil d'export avec les améliorations optionnelles"""

    # Profils existants restent inchangés
    from main import CRF_PROFILES
    base = CRF_PROFILES.get(base_profile, CRF_PROFILES["balanced"]).copy()

    if not enhancements:
        return base

    # Ajouter les améliorations sans modifier le profil original
    base["color_grading"] = enhancements.get("color_grading")
    base["stabilization"] = enhancements.get("stabilization", False)
    base["special_effects"] = enhancements.get("special_effects", [])
    base["animated_subs"] = enhancements.get("animated_subs", False)

    # Support 4K : adapter le bitrate
    if enhancements.get("output_resolution") == "4k":
        base["bitrate_multiplier"] = 2.5
        base["preset"] = "slow"  # 4K nécessite un preset plus lent

    return base


def save_enhancement_preset(preset_name: str, config: dict, preset_path: Optional[Path] = None) -> Path:
    """Sauvegarde un preset d'amélioration réutilisable"""
    if preset_path is None:
        preset_path = Path.home() / "Documents" / "OnaVideoMaker" / "assets" / "enhancements"

    preset_path.mkdir(parents=True, exist_ok=True)
    preset_file = preset_path / f"{preset_name}.json"

    with open(preset_file, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    return preset_file


def load_enhancement_preset(preset_name: str, preset_path: Optional[Path] = None) -> Optional[dict]:
    """Charge un preset d'amélioration sauvegardé"""
    if preset_path is None:
        preset_path = Path.home() / "Documents" / "OnaVideoMaker" / "assets" / "enhancements"

    preset_file = preset_path / f"{preset_name}.json"
    if preset_file.exists():
        with open(preset_file, "r", encoding="utf-8") as f:
            return json.load(f)

    return None


# Pré-configuration recommandée pour amélioration rapide
QUICK_UPGRADE_PRESETS = {
    "cinematic": {
        "color_grading": "cinematic",
        "special_effects": ["motion_blur", "light_leak"],
        "animated_subs": "fade_in",
        "stabilization": True,
        "output_resolution": "1080p",
        "desc": "Rendu cinéma automatique"
    },
    "gaming": {
        "color_grading": "cool",
        "special_effects": ["glitch", "cinematic_zoom"],
        "animated_subs": "pop",
        "stabilization": True,
        "output_resolution": "1080p",
        "desc": "Optimisé gameplay streaming"
    },
    "social": {
        "color_grading": "vibrant",
        "special_effects": ["motion_blur"],
        "animated_subs": "slide_bottom",
        "stabilization": False,
        "output_resolution": "1080p",
        "desc": "TikTok/Instagram optimal"
    },
    "ultra_cinema": {
        "color_grading": "cinematic",
        "special_effects": ["motion_blur", "light_leak"],
        "animated_subs": "wave",
        "stabilization": True,
        "output_resolution": "4k",
        "codec_preference": "hevc",
        "desc": "4K cinéma haute qualité"
    },
}


def get_enhancement_summary(config: dict) -> str:
    """Génère un résumé lisible des améliorations appliquées"""
    summary = []

    if "color_grading" in config and config["color_grading"]:
        preset = COLOR_GRADING_PRESETS.get(config["color_grading"], {})
        summary.append(f"🎨 Color grading: {preset.get('desc', config['color_grading'])}")

    if config.get("stabilization"):
        summary.append("🎬 Stabilisation vidéo: Activée")

    if config.get("special_effects"):
        effects = [SPECIAL_EFFECTS.get(e, {}).get("desc", e) for e in config["special_effects"]]
        summary.append(f"✨ Effets spéciaux: {', '.join(effects)}")

    if config.get("animated_subs"):
        style = ANIMATED_SUBTITLE_STYLES.get(config["animated_subs"], {})
        summary.append(f"📝 Sous-titres animés: {style.get('desc', config['animated_subs'])}")

    if config.get("output_resolution") and config.get("output_resolution") != "1080p":
        summary.append(f"📺 Résolution: {config['output_resolution'].upper()}")

    return "\n".join(summary)


if __name__ == "__main__":
    # Test/démo
    print("Video Enhancement Module - Test")
    print("=" * 60)

    for preset_name, preset_config in QUICK_UPGRADE_PRESETS.items():
        print(f"\n📌 Preset: {preset_name}")
        print(get_enhancement_summary(preset_config))
        print("-" * 60)
