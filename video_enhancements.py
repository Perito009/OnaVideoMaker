"""Améliorations visuelles optionnelles : étalonnage, effets, stabilisation, sous-titres animés.

Tous les filtres ont été validés avec FFmpeg. Rien n'est actif tant qu'un preset n'est pas choisi.
"""

import json
from pathlib import Path
from typing import Callable, Optional

SUBTITLE_BOTTOM_MARGIN = 365
DEFAULT_FACECAM_HEIGHT = 624
_SUBTITLE_BASELINE = 1920 - SUBTITLE_BOTTOM_MARGIN

COLOR_GRADING_PRESETS = {
    "cinematic": {"curves": "0/0.025 0.5/0.51 1/0.985", "saturation": 1.06, "contrast": 1.04, "brightness": 0.0,
                  "desc": "Cinéma professionnel"},
    "vibrant": {"curves": "0/0 0.5/0.52 1/1", "saturation": 1.3, "contrast": 1.1, "brightness": 0.0,
                "desc": "Couleurs vives (TikTok/Instagram)"},
    "warm": {"curves": "0/0 0.5/0.5 1/1", "saturation": 1.05, "contrast": 1.08, "brightness": 0.05,
             "balance": "rh=0.1", "desc": "Ambiance chaleureuse"},
    "cool": {"curves": "0/0.02 0.5/0.5 1/0.98", "saturation": 1.1, "contrast": 1.12, "brightness": -0.02,
             "balance": "bh=0.1", "desc": "Ambiance froide/gaming"},
    "noir": {"curves": "0/0 0.5/0.45 1/1", "saturation": 0.0, "contrast": 1.3, "brightness": -0.08,
             "desc": "Noir & blanc cinéma"},
}

# Les filtres d'effet s'appliquent au cadre vertical final ; {W}x{H} est la taille de la toile.
SPECIAL_EFFECTS = {
    "glitch": {"desc": "Accent RVB bref sur les débuts de zoom",
               "filter": "rgbashift=rh=4:bh=-4:enable='{accents}'"},
    "cinematic_zoom": {"desc": "Zoom cinématique lent",
                       "filter": "fps=30,zoompan=z='1+0.03*(1-cos(PI*min(on/{zoom_frames},1)))':x='iw/2-(iw/zoom/2)':"
                                 "y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps=30"},
    "motion_blur": {"desc": "Flou de mouvement léger", "filter": "tmix=frames=2:weights='1 4'"},
    "light_leak": {"desc": "Lueur chaude discrète à l'ouverture",
                   "filter": "drawbox=x=0:y=0:w=iw:h=ih:color=0xFF9040@0.04:t=fill:enable='lt(t,0.35)'"},
}

ANIMATED_SUBTITLE_STYLES = {
    "fade_in": {"desc": "Fondu", "tags": r"\fad(55,35)"},
    "pop": {"desc": "Pop dynamique", "tags": r"\fscx93\fscy93\t(0,95,\fscx100\fscy100)"},
    "slide_bottom": {"desc": "Glissé court dans le cadre",
                     "tags": rf"\move(540,{_SUBTITLE_BASELINE + 34},540,{_SUBTITLE_BASELINE},0,100)"},
    "wave": {"desc": "Rebond", "tags": r"\t(0,80,\fscx106\fscy106)\t(80,180,\fscx100\fscy100)"},
    "reaction_pop": {"desc": "Pop expressif", "tags": r"\fscx90\fscy90\t(0,65,\fscx106\fscy106)\t(65,140,\fscx100\fscy100)"},
}

QUICK_UPGRADE_PRESETS = {
    "cinematic": {"color_grading": "cinematic", "special_effects": ["light_leak"], "animated_subs": "fade_in",
                  "stabilization": True, "desc": "Rendu cinéma"},
    "gaming": {"color_grading": "cool", "special_effects": ["glitch"], "animated_subs": "pop",
               "stabilization": False, "desc": "Optimisé gameplay"},
    "social": {"color_grading": "vibrant", "special_effects": ["motion_blur"], "animated_subs": "slide_bottom",
               "stabilization": False, "desc": "TikTok/Instagram"},
    "dynamic": {"color_grading": "vibrant", "special_effects": ["cinematic_zoom"], "animated_subs": "wave",
                "stabilization": False, "desc": "Dynamique (zoom lent)"},
    "streamer_reaction": {"color_grading": "vibrant", "animated_subs": "reaction_pop",
                          "facecam_height": 960, "desc": "Réaction streamer"},
}


def build_color_grading_filter(preset: Optional[str] = None, custom_config: Optional[dict] = None) -> str:
    config = COLOR_GRADING_PRESETS.get(preset) if preset else custom_config
    if not config:
        return ""
    parts = []
    if config.get("curves"):
        parts.append(f"curves=all='{config['curves']}'")
    parts.append(f"eq=saturation={config.get('saturation', 1)}:contrast={config.get('contrast', 1)}"
                 f":brightness={config.get('brightness', 0)}")
    if config.get("balance"):
        parts.append(f"colorbalance={config['balance']}")
    return ",".join(parts)


def build_effects_filter(effects: list[str] | None, width: int = 1080, height: int = 1920, *,
                         duration: float = 0.0, accent_times: list[float] | None = None) -> str:
    accents = []
    last_accent = float("-inf")
    for start in sorted(accent_times or []):
        if start - last_accent >= 2.0 and 0 <= start < duration:
            accents.append(f"between(t,{start:.3f},{min(duration, start + 0.075):.3f})")
            last_accent = start
    filters = [SPECIAL_EFFECTS[name]["filter"].format(
        W=width, H=height, zoom_frames=max(1.0, duration * 30 - 1), accents="+".join(accents),
    ) for name in effects or [] if name in SPECIAL_EFFECTS and (name != "glitch" or accents)]
    return ",".join(filters)


def build_video_filter(preset: dict, width: int = 1080, height: int = 1920, *,
                       duration: float = 0.0, accent_times: list[float] | None = None) -> str:
    """Chaîne de filtres (étalonnage puis effets) à appliquer au cadre vertical ; vide sans preset."""
    parts = [build_color_grading_filter(preset.get("color_grading")),
             build_effects_filter(preset.get("special_effects"), width, height,
                                  duration=duration, accent_times=accent_times)]
    return ",".join(p for p in parts if p)


def get_preset(name: str) -> dict:
    return QUICK_UPGRADE_PRESETS.get(name or "", {})


def stabilize_video(run: Callable[[list[str]], None], source: Path, output: Path, work_dir: Path,
                    smoothing: int = 10, *, frame_height: int = 1080) -> bool:
    """Stabilisation en deux passes. Retourne False (source inchangée) si vidstab est indisponible ou échoue."""
    transforms = (work_dir / "stab.trf").as_posix().replace(":", "\\:")
    max_shift = max(1, round(frame_height * 0.012))
    try:
        run(["ffmpeg", "-y", "-i", str(source), "-vf", f"vidstabdetect=shakiness=5:result='{transforms}'",
             "-f", "null", "-"])
        run(["ffmpeg", "-y", "-i", str(source), "-vf",
             f"vidstabtransform=input='{transforms}':smoothing={smoothing}:optzoom=0:zoom=4:"
             f"maxshift={max_shift}:maxangle=0.005:interpol=bicubic",
             "-c:v", "libx264", "-preset", "fast", "-crf", "16", "-c:a", "copy", str(output)])
    except RuntimeError as exc:
        print(f"[Stabilisation] Ignorée : {exc}")
        output.unlink(missing_ok=True)
        return False
    if not output.is_file() or output.stat().st_size == 0:
        print("[Stabilisation] Ignorée : aucun fichier vidéo produit.")
        return False
    return True


def subtitle_animation_tags(style: str) -> str:
    """Bloc de balises ASS (« {\\...} ») pour un style d'animation, vide si le style est inconnu."""
    tags = ANIMATED_SUBTITLE_STYLES.get(style or "", {}).get("tags")
    return "{" + tags + "}" if tags else ""


def get_enhancement_summary(config: dict) -> str:
    lines = []
    if config.get("color_grading"):
        lines.append("Étalonnage : " + COLOR_GRADING_PRESETS.get(config["color_grading"], {}).get("desc", ""))
    if config.get("stabilization"):
        lines.append("Stabilisation : activée")
    if config.get("special_effects"):
        lines.append("Effets : " + ", ".join(SPECIAL_EFFECTS[e]["desc"] for e in config["special_effects"]
                                              if e in SPECIAL_EFFECTS))
    if config.get("animated_subs"):
        lines.append("Sous-titres : " + ANIMATED_SUBTITLE_STYLES.get(config["animated_subs"], {}).get("desc", ""))
    return "\n".join(lines)


def save_enhancement_preset(name: str, config: dict, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{Path(name).name}.json"
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def load_enhancement_preset(name: str, directory: Path) -> Optional[dict]:
    path = directory / f"{Path(name).name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
