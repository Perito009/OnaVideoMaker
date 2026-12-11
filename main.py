import json
import hashlib
import math
import os
import re
import subprocess
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import BinaryIO, NamedTuple
import av
from faster_whisper import WhisperModel
from faster_whisper.utils import download_model

try:
    import cv2
except ImportError:  # détection de visage indisponible : repli sur la détection par couleur de peau
    cv2 = None
try:
    from faster_whisper import BatchedInferencePipeline
except ImportError:  # faster-whisper < 1.1
    BatchedInferencePipeline = None
from openai import OpenAI
from llm_providers import chat_completion
import video_enhancements as enhancements

# ==========================================
# CONFIGURATION GÉNÉRALE
# ==========================================
import shutil
import sys

FROZEN = getattr(sys, "frozen", False)
# Ressources embarquées (assets par défaut, ffmpeg) vs dossier de données utilisateur modifiable
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
BASE_DIR = (Path.home() / "Documents" / "OnaVideoMaker") if FROZEN else Path(__file__).parent
INPUT_DIR = BASE_DIR / "input"
WORK_DIR = BASE_DIR / "work"
OUTPUT_DIR = BASE_DIR / "output"
MEMES_DIR = BASE_DIR / "assets" / "memes"
SFX_DIR = BASE_DIR / "assets" / "sfx"
MUSIC_DIR = BASE_DIR / "assets" / "music"
ASSET_DESCRIPTIONS_PATH = BASE_DIR / "assets" / "descriptions.json"

for d in [INPUT_DIR, WORK_DIR, OUTPUT_DIR, MEMES_DIR, SFX_DIR, MUSIC_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Premier lancement de la version installée : copie les assets fournis avec l'application
if FROZEN:
    for sub in ("memes", "sfx"):
        bundled = RESOURCE_DIR / "assets" / sub
        target = BASE_DIR / "assets" / sub
        if bundled.is_dir() and not any(target.iterdir()):
            for f in bundled.iterdir():
                if f.is_file():
                    shutil.copy2(f, target / f.name)

_bundled_ffmpeg = RESOURCE_DIR / "bin" / "ffmpeg.exe"
FFMPEG = str(_bundled_ffmpeg) if _bundled_ffmpeg.exists() else (shutil.which("ffmpeg") or "ffmpeg")
# Évite l'ouverture d'une fenêtre console à chaque appel FFmpeg dans l'application fenêtrée
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_ffmpeg(cmd: list[str]) -> None:
    """Exécute FFmpeg et remonte la fin du log d'erreur en cas d'échec."""
    global FFMPEG
    cmd = [FFMPEG if c == "ffmpeg" else c for c in cmd[:1]] + cmd[1:]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and Path(cmd[0]) == _bundled_ffmpeg:
        alternative = shutil.which("ffmpeg")
        if alternative and os.path.normcase(os.path.realpath(alternative)) != os.path.normcase(os.path.realpath(cmd[0])):
            print("[FFmpeg] WARN  La version fournie ne démarre pas (DLL manquante).")
            print(f"[FFmpeg]  Utilisation de la version système : {alternative}")
            cmd[0] = alternative
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                  creationflags=_NO_WINDOW)
            if proc.returncode == 0:
                FFMPEG = alternative
                print("[FFmpeg] OK Fallback réussi")
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", errors="replace")[-1500:]
        if (proc.returncode & 0xFFFFFFFF) == 0xC0000135:
            raise RuntimeError(
                "[FFmpeg] ERREUR: Une bibliothèque système est manquante.\n"
                "Solutions:\n"
                "1. Téléchargez FFmpeg standalone: https://ffmpeg.org/download.html\n"
                "2. Extrayez dans: bin/ffmpeg.exe\n"
                "3. Redémarrez l'application"
            )
        raise RuntimeError(f"[FFmpeg] ERREUR (code {proc.returncode}):\n{tail}")

# Clés API (définies via variables d'environnement ou injectées par l'interface)
# NOTE: Validation de OPENAI_API_KEY déplacée vers Worker.run() (après GUI disponible)
_openai_key = os.getenv("OPENAI_API_KEY", "").strip()
if _openai_key:
    client = OpenAI(api_key=_openai_key)
else:
    # Placeholder pour permettre au GUI de démarrer
    # La vraie validation se fera dans Worker.run() quand l'utilisateur lance le traitement
    client = None

MODEL_NAME = "gpt-4o-mini"

# Profils d'export intelligents (v1.2.0 - Optimisation CRF)
export_profile = os.getenv("EXPORT_PROFILE", "balanced")  # maximum, balanced, fast
CRF_PROFILES = {
    "maximum": {"crf": 16, "preset": "slow", "audio": "256k", "desc": "Archivage/YouTube (max qualité)"},
    "balanced": {"crf": 20, "preset": "medium", "audio": "192k", "desc": "TikTok optimal (défaut)"},
    "fast": {"crf": 24, "preset": "faster", "audio": "128k", "desc": "Web/Mobile (compression max)"},
}

# Style visuel optionnel ; vide = aucun effet de style.
ENHANCEMENT_PRESET = os.getenv("ENHANCEMENT_PRESET", "")

# Coordonnées de recadrage sur ta source 1920x1080 : "largeur:hauteur:x:y"
FACECAM_CROP = "iw*0.17188:ih*0.25926:iw*0.6875:ih*0.74074"
GAMEPLAY_CROP = "iw:ih:0:0"


def _clamped_crop(spec: str) -> str:
    """Borne un recadrage w:h:x:y aux dimensions réelles de la vidéo source."""
    try:
        w, h, x, y = (float(v) for v in spec.split(":"))
    except ValueError:
        return spec  # expressions relatives (iw, ih…) déjà indépendantes de la résolution
    return (f"w='min({w:g},iw)':h='min({h:g},ih)':"
            f"x='min({x:g},iw-ow)':y='min({y:g},ih-oh)'")


def get_video_duration(video_path: Path) -> float:
    """Retourne la durée du flux vidéo en secondes."""
    with av.open(str(video_path)) as container:
        if not container.streams.video:
            raise ValueError(f"Aucun flux vidéo dans {video_path.name}.")
        stream = container.streams.video[0]
        if stream.duration is not None and stream.time_base is not None:
            duration = float(stream.duration * stream.time_base)
        elif container.duration is not None:
            duration = container.duration / av.time_base
        else:
            raise ValueError(f"Durée vidéo indisponible pour {video_path.name}.")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Durée vidéo invalide pour {video_path.name}.")
    return duration


def get_video_height(video_path: Path) -> int:
    """Hauteur en pixels du flux vidéo (1080 si illisible, pour ne rien modifier au rendu)."""
    try:
        with av.open(str(video_path)) as container:
            return container.streams.video[0].height or 1080
    except (av.error.FFmpegError, IndexError):
        return 1080


def _validate_time_range(item: dict, start_key: str, end_key: str, duration: float, description: str) -> tuple[float, float]:
    try:
        start, end = float(item[start_key]), float(item[end_key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{description} : horaires invalides pour une durée de {duration:.3f} s.") from exc
    # Tolérance de 10 ms : les durées calculées en flottants (fin - début) ne tombent pas pile sur la valeur de l'IA
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration + 0.01):
        raise ValueError(
            f"{description} : intervalle {start}–{end} s hors de la durée autorisée de {duration:.3f} s. "
            "Relance le traitement pour obtenir une réponse IA valide."
        )
    return start, end


def validate_clip_times(clip: dict, video_duration: float) -> None:
    _validate_time_range(clip, "start_time", "end_time", video_duration, "Sélection du clip")


def _clamp_cut_overshoot(cuts, duration: float, tolerance: float = 0.5):
    """Ramène à la durée du clip une fin de coupe qui la dépasse de moins de `tolerance` s (arrondi de l'IA)."""
    if not isinstance(cuts, list):
        return cuts
    fixed = []
    for cut in cuts:
        try:
            start, end = float(cut["start"]), float(cut["end"])
        except (KeyError, TypeError, ValueError):
            return cuts
        if duration < end <= duration + tolerance and start < duration:
            cut = {**cut, "end": duration}
        fixed.append(cut)
    return fixed


def validate_cut_times(cuts: list[dict] | None, clip_duration: float) -> float:
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("Plan de découpe invalide : aucun segment à conserver.")
    total = 0.0
    for cut in cuts:
        start, end = _validate_time_range(cut, "start", "end", clip_duration, "Plan de découpe")
        total += end - start
    return total


def _map_interval_to_cuts(start: float, end: float, cuts: list[dict], *,
                          include_points: bool = False) -> list[tuple[float, float]]:
    """Map an interval onto the concatenated timeline, optionally retaining zero-duration tokens."""
    mapped = []
    offset = 0.0
    for cut in cuts:
        cut_start, cut_end = float(cut["start"]), float(cut["end"])
        overlap_start, overlap_end = max(start, cut_start), min(end, cut_end)
        if overlap_start < overlap_end or (include_points and start == end and cut_start <= start < cut_end):
            mapped.append((offset + overlap_start - cut_start, offset + overlap_end - cut_start))
        offset += cut_end - cut_start
    return mapped


def _resolve_asset_path(directory: Path, filename: str, asset_type: str) -> Path:
    if (
        not isinstance(filename, str)
        or not filename
        or filename in {".", ".."}
        or Path(filename).name != filename
        or any(separator in filename for separator in ("/", "\\", ":"))
        or any(ord(char) < 32 for char in filename)
    ):
        raise ValueError(f"{asset_type} hors du dossier autorisé.")
    root = directory.resolve()
    path = (root / filename).resolve()
    if path.parent != root:
        raise ValueError(f"{asset_type} hors du dossier autorisé.")
    return path


def prune_invisible_overlays(plan: dict, clip_duration: float) -> int:
    """Retire du plan les mèmes qui n'apparaîtraient pas dans le rendu (et leur bruitage associé) ; un bruitage seul est conservé."""
    cuts = plan.get("cuts_to_keep") or [{"start": 0.0, "end": clip_duration}]
    kept, removed = [], 0
    for overlay in plan.get("overlays", []):
        meme = str(overlay.get("meme_file") or "").strip()
        if meme:
            try:
                meme_path = _resolve_asset_path(MEMES_DIR, meme, "Mème")
                visible = meme_path.is_file()
            except ValueError:
                visible = False
            if visible and "timeline_time" not in overlay:
                try:
                    start = float(overlay.get("time", 0.0))
                    length = max(0.3, float(overlay.get("duration", 2.0)))
                    mapped = _map_interval_to_cuts(start, start + length, cuts)
                    inside = any(float(c["start"]) <= start < float(c["end"]) for c in cuts)
                    visible = inside and bool(mapped) and mapped[0][1] - mapped[0][0] >= 0.2
                except (TypeError, ValueError):
                    visible = False
            if not visible:
                print(f"[Overlay] Mème retiré (invisible au rendu) : {meme}")
                overlay["meme_file"] = ""
                overlay["sfx_file"] = ""
                removed += 1
        if overlay.get("meme_file") or overlay.get("sfx_file"):
            kept.append(overlay)
    plan["overlays"] = kept
    return removed


def _speech_intervals(words: list[dict]) -> list[tuple[float, float]]:
    intervals = []
    for word in sorted(words, key=lambda item: item["start"]):
        start, end = float(word["start"]), float(word["end"])
        if end <= start:
            continue
        if intervals and start <= intervals[-1][1] + 0.25:
            intervals[-1] = (intervals[-1][0], max(end, intervals[-1][1]))
        else:
            intervals.append((start, end))
    return intervals


FACE_MODEL = RESOURCE_DIR / "assets" / "models" / "face_detection_yunet_2023mar.onnx"


def _sample_frames(video_path: Path, width: int, height: int, pix_fmt: str, samples: int, interval: int):
    """Extrait `samples` images (une toutes les `interval` s) via FFmpeg ; None si la lecture échoue."""
    import numpy as np

    cmd = [FFMPEG, "-v", "error", "-i", str(video_path),
           "-vf", f"fps=1/{interval},scale={width}:{height}", "-frames:v", str(samples),
           "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and shutil.which("ffmpeg"):
        cmd[0] = shutil.which("ffmpeg")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    channels = 3 if pix_fmt in ("rgb24", "bgr24") else 1
    frame_size = width * height * channels
    count = len(proc.stdout) // frame_size
    if proc.returncode != 0 or count < 3:
        return None
    shape = (count, height, width, 3) if channels == 3 else (count, height, width)
    return np.frombuffer(proc.stdout[:count * frame_size], np.uint8).reshape(shape)


def pick_stable_face(detections: list[list[tuple]], frame_count: int, width: int, height: int):
    """Choisit le visage qui revient au même endroit sur le plus d'images (la webcam), sinon None.

    `detections` : une liste de (x, y, w, h, score) par image. Un visage de jeu ou de décor change de place,
    celui de la webcam reste fixe.
    """
    import numpy as np

    tolerance = 0.06 * width
    clusters = []  # chaque cluster : centre moyen + une détection par image
    for frame_index, faces in enumerate(detections):
        for x, y, w, h, score in faces:
            center = (x + w / 2, y + h / 2)
            for cluster in clusters:
                if abs(cluster["center"][0] - center[0]) < tolerance and abs(cluster["center"][1] - center[1]) < tolerance:
                    if frame_index not in cluster["frames"]:
                        cluster["frames"][frame_index] = (x, y, w, h, score)
                        points = [(fx + fw / 2, fy + fh / 2) for fx, fy, fw, fh, _ in cluster["frames"].values()]
                        cluster["center"] = tuple(np.mean(points, axis=0))
                    break
            else:
                clusters.append({"center": center, "frames": {frame_index: (x, y, w, h, score)}})
    if not clusters:
        return None
    best = max(clusters, key=lambda c: (len(c["frames"]), sum(d[4] for d in c["frames"].values())))
    if len(best["frames"]) < max(3, 0.25 * frame_count):
        return None
    boxes = np.array([d[:4] for d in best["frames"].values()], dtype=float)
    x, y, w, h = np.median(boxes, axis=0)
    return x, y, w, h


def _camera_rect_around_face(face: tuple, width: int, height: int) -> dict:
    """Cadre au format de la zone webcam du montage (1080x624) centré sur le visage, en base 1920x1080."""
    x, y, w, h = face
    cam_w = min(w * 4.0, width)
    cam_h = cam_w * 624 / 1080
    if cam_h > height:
        cam_h = height
        cam_w = cam_h * 1080 / 624
    left = min(max(x + w / 2 - cam_w / 2, 0), width - cam_w)
    top = min(max(y + h / 2 - cam_h / 2, 0), height - cam_h)
    ratio_x, ratio_y = 1920 / width, 1080 / height
    return {"cam_w": int(cam_w * ratio_x), "cam_h": int(cam_h * ratio_y),
            "cam_x": int(left * ratio_x), "cam_y": int(top * ratio_y)}


def detect_facecam(video_path: Path, samples: int = 24, interval: int = 20) -> dict | None:
    """Repère la webcam du streamer.

    Utilise le détecteur de visages YuNet (OpenCV) quand il est disponible, sinon la couleur de peau.
    Retourne {"cam_w", "cam_h", "cam_x", "cam_y"} sur une base 1920x1080, ou None si rien de fiable n'est trouvé.
    """
    if cv2 is not None and FACE_MODEL.exists():
        return _detect_facecam_with_yunet(video_path, samples, interval)
    return _detect_facecam_by_skin(video_path, samples, interval)


def _detect_facecam_with_yunet(video_path: Path, samples: int, interval: int) -> dict | None:
    width, height = 640, 360
    frames = _sample_frames(video_path, width, height, "bgr24", samples, interval)
    if frames is None:
        return None
    detector = cv2.FaceDetectorYN.create(str(FACE_MODEL), "", (width, height), 0.7, 0.3, 5000)
    detections = []
    for frame in frames:
        _, faces = detector.detect(frame)
        detections.append([] if faces is None else [tuple(float(v) for v in face[:4]) + (float(face[-1]),)
                                                     for face in faces])
    face = pick_stable_face(detections, len(frames), width, height)
    return _camera_rect_around_face(face, width, height) if face else None


def _detect_facecam_by_skin(video_path: Path, samples: int = 24, interval: int = 20) -> dict | None:
    """Repère la webcam (visage) dans un coin de la vidéo grâce à la couleur de peau."""
    import numpy as np

    width, height = 320, 180
    frames = _sample_frames(video_path, width, height, "rgb24", samples, interval)
    if frames is None:
        return None
    frames = frames.astype(np.float32)
    # Peau en YCbCr, observée de façon persistante : un visage reste au même endroit, pas le décor du jeu
    r, g, b = frames[..., 0], frames[..., 1], frames[..., 2]
    cb = 128 - 0.168736 * r - 0.331264 * g + 0.5 * b
    cr = 128 + 0.5 * r - 0.418688 * g - 0.081312 * b
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    skin = (cb > 77) & (cb < 127) & (cr > 133) & (cr < 173) & (luma > 60)
    freq = skin.mean(axis=0)

    corner_w, corner_h = int(width * 0.4), int(height * 0.55)
    corners = {
        "haut-gauche": (0, 0), "haut-droite": (width - corner_w, 0),
        "bas-gauche": (0, height - corner_h), "bas-droite": (width - corner_w, height - corner_h),
    }
    best = None
    for name, (cx, cy) in corners.items():
        region = freq[cy:cy + corner_h, cx:cx + corner_w] > 0.6
        score = int(region.sum())
        if best is None or score > best[0]:
            best = (score, cx, cy, region)
    score, cx, cy, region = best
    if score < width * height * 0.003:
        return None

    ys, xs = np.nonzero(region)
    x0, x1 = np.percentile(xs, [15, 85]) + cx
    y0, y1 = np.percentile(ys, [15, 85]) + cy
    # Cadre au format de la zone webcam du montage (1080x624), avec marge autour du visage
    cam_w = max(x1 - x0, 1) * 2.2
    cam_h = cam_w * 624 / 1080
    center_x, center_y = (x0 + x1) / 2, (y0 + y1) / 2
    cam_w, cam_h = min(cam_w, width), min(cam_h, height)
    x = min(max(center_x - cam_w / 2, 0), width - cam_w)
    y = min(max(center_y - cam_h / 2, 0), height - cam_h)
    ratio_x, ratio_y = 1920 / width, 1080 / height
    return {"cam_w": int(cam_w * ratio_x), "cam_h": int(cam_h * ratio_y),
            "cam_x": int(x * ratio_x), "cam_y": int(y * ratio_y)}

# Mots / emotes clés indiquant une réaction forte dans le chat
HYPE_KEYWORDS = {
    "clip", "ptdr", "mdr", "lol", "lmao", "kekw", "lul", "omegalul",
    "no way", "insane", "incroyable", "dinguerie", "w", "gg", "rip", "f"
}


# ==========================================
# ÉTAPE 1A : ANALYSE DES PICS DU CHAT TWITCH
# ==========================================
def _extract_chat_timestamp_sec(msg: dict) -> float | None:
    """Extrait le timestamp en secondes depuis différents formats de JSON chat Twitch."""
    if isinstance(msg.get("content_offset_seconds"), (int, float)):
        return float(msg["content_offset_seconds"])
    if isinstance(msg.get("offset"), (int, float)):
        return float(msg["offset"])
    if isinstance(msg.get("time"), (int, float)):
        return float(msg["time"])
    return None


def _extract_chat_text(msg: dict) -> str:
    """Extrait le texte du message quel que soit le schéma du JSON."""
    if isinstance(msg.get("message"), dict):
        body = msg["message"].get("body", "")
        if isinstance(body, str):
            return body
    if isinstance(msg.get("body"), str):
        return msg["body"]
    if isinstance(msg.get("text"), str):
        return msg["text"]
    return ""


def detect_chat_peaks(chat_json_path: Path | None, bucket_sec: int = 15) -> list[dict]:
    """Détecte les fenêtres où l'activité et/ou les mots-clés du chat explosent."""
    if not chat_json_path or not chat_json_path.exists():
        print("[Chat] Aucun fichier JSON de chat trouvé, poursuite avec transcription seule.")
        return []

    raw_data = json.loads(chat_json_path.read_text(encoding="utf-8"))
    if isinstance(raw_data, dict):
        messages = raw_data.get("comments") or raw_data.get("messages") or []
    elif isinstance(raw_data, list):
        messages = raw_data
    else:
        messages = []

    buckets: dict[int, dict] = defaultdict(lambda: {"count": 0, "hype_hits": 0, "samples": []})

    for msg in messages:
        ts = _extract_chat_timestamp_sec(msg)
        if ts is None or ts < 0:
            continue
        text = _extract_chat_text(msg).strip()
        bucket_idx = int(ts // bucket_sec)
        b = buckets[bucket_idx]
        b["count"] += 1

        lower_text = text.lower()
        tokens = set(re.findall(r"[a-z0-9_]+", lower_text))
        if (tokens & HYPE_KEYWORDS) or any(k in lower_text for k in ("no way",)):
            b["hype_hits"] += 1

        if text and len(b["samples"]) < 4:
            b["samples"].append(text[:60])

    if not buckets:
        print("[Chat] Aucun message horodaté exploitable dans le JSON.")
        return []

    counts = [v["count"] for v in buckets.values()]
    avg_count = sum(counts) / len(counts)
    threshold = max(4.0, avg_count * 2.2)

    peaks = []
    for idx in sorted(buckets.keys()):
        b = buckets[idx]
        if b["count"] >= threshold or b["hype_hits"] >= 3:
            start_s = float(idx * bucket_sec)
            end_s = float((idx + 1) * bucket_sec)
            score = round((b["count"] / max(1.0, avg_count)) + (b["hype_hits"] * 0.4), 2)
            peaks.append({
                "start_sec": start_s,
                "end_sec": end_s,
                "msg_count": b["count"],
                "hype_hits": b["hype_hits"],
                "hype_score": score,
                "sample_messages": b["samples"],
            })

    peaks.sort(key=lambda x: x["hype_score"], reverse=True)
    top_peaks = peaks[:25]
    top_peaks.sort(key=lambda x: x["start_sec"])

    (WORK_DIR / "chat_peaks.json").write_text(
        json.dumps(top_peaks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[Chat] {len(top_peaks)} pic(s) de chat détecté(s) (moyenne : {avg_count:.1f} msg/{bucket_sec}s).")
    return top_peaks


# ==========================================
# ÉTAPE 1B : TRANSCRIPTION MOT À MOT
# ==========================================
def _collect_words(segments) -> list[dict]:
    words_data = []
    for segment in segments:
        if not segment.words:
            continue
        for w in segment.words:
            words_data.append({
                "word": w.word.strip(),
                "start": round(float(w.start), 2),
                "end": round(float(w.end), 2),
            })
    return words_data


def _transcribe_words(model: WhisperModel, video_path: Path, on_gpu: bool) -> list[dict]:
    """Transcription rapide : décodage glouton (beam 1), silences ignorés (VAD) et lots de segments en parallèle.

    Mesuré sur 3 min d'audio (CPU, modèle small) : 107 s → 20 s.
    """
    options = {"language": None, "word_timestamps": True, "beam_size": 1}
    if BatchedInferencePipeline is not None:
        try:
            segments, _ = BatchedInferencePipeline(model).transcribe(
                str(video_path), batch_size=16 if on_gpu else 8, without_timestamps=False, **options)
            return _collect_words(segments)
        except Exception as exc:
            print(f"[Whisper] Mode par lots indisponible ({exc}), passage en mode standard...")
    segments, _ = model.transcribe(
        str(video_path), vad_filter=True, vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False, **options)
    return _collect_words(segments)


def _load_whisper_cpu_files(model_path: Path, cpu_threads: int) -> WhisperModel:
    names = ("config.json", "tokenizer.json", "preprocessor_config.json",
             "vocabulary.txt", "vocabulary.json")
    files: dict[str, bytes | BinaryIO] = {
        name: (model_path / name).read_bytes() for name in names if (model_path / name).is_file()
    }
    with (model_path / "model.bin").open("rb") as model_file:
        files["model.bin"] = model_file
        return WhisperModel(
            str(model_path), device="cpu", compute_type="int8", cpu_threads=cpu_threads, files=files
        )


def _load_whisper_cpu_from(model: str, cpu_threads: int, *, local: bool = False) -> WhisperModel:
    try:
        return WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=cpu_threads)
    except RuntimeError as exc:
        if "Unable to open file 'model.bin'" not in str(exc):
            raise
        print(f"[Whisper] Ouverture native de {model} impossible : {exc}")
        print("[Whisper] Nouvelle tentative par lecture Python du modèle (mémoire supplémentaire nécessaire).")
        model_path = Path(model if local else download_model(model))
        return _load_whisper_cpu_files(model_path, cpu_threads)


def _load_whisper_cpu(model_size: str, cpu_threads: int) -> WhisperModel:
    try:
        return _load_whisper_cpu_from(model_size, cpu_threads)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 448:
            raise
        print(f"[Whisper] Cache Windows inaccessible (WinError 448) : {exc}")
        print("[Whisper] Téléchargement du modèle dans un dossier isolé ; connexion et espace disque nécessaires.")
        model_key = hashlib.sha256(model_size.encode("utf-8")).hexdigest()
        model_root = BASE_DIR / "whisper_models" / model_key
        model_path = download_model(
            model_size, output_dir=str(model_root / "model"), cache_dir=str(model_root / "cache")
        )
        return _load_whisper_cpu_from(model_path, cpu_threads, local=True)


def transcribe_video(
    video_path: Path,
    model_size: str = "medium",
    device: str = "auto",
    cpu_threads: int | None = None,
) -> list[dict]:
    """Transcrit la vidéo en liste de mots avec leurs timestamps exacts (GPU si dispo, sinon CPU)."""
    try:
        stat = video_path.stat()
        signature = f"{video_path.resolve()}|{stat.st_size}|{stat.st_mtime_ns}"
    except OSError:
        signature = str(video_path)
    fingerprint = hashlib.sha1(f"auto-language|{signature}".encode("utf-8")).hexdigest()[:10]
    cache_file = WORK_DIR / f"{video_path.stem}_{fingerprint}_{model_size}_words.json"
    if cache_file.exists():
        print(f"[Cache] Transcription chargée depuis {cache_file.name}")
        return json.loads(cache_file.read_text(encoding="utf-8"))

    print(f"[Whisper] Transcription de {video_path.name} en cours...")
    print(f"[Whisper] Modèle: {model_size} | Device: {device}")
    print("[Whisper] [TIME]  ATTENTION: Cette étape peut prendre 5-30 minutes selon votre matériel")

    model = None
    using_gpu = False
    if device in ("auto", "cuda"):
        try:
            print("[Whisper] Tentative: GPU CUDA...")
            model = WhisperModel(model_size, device="cuda", compute_type="float16")
            using_gpu = True
            print("[Whisper] OK GPU CUDA détecté et activé")
        except Exception as exc:
            print(f"[Whisper] ERR GPU indisponible ({exc})")

    if model is None:
        print(f"[Whisper] Utilisation du CPU ({cpu_threads or os.cpu_count()} cœurs)...")

        # Stratégie de fallback: essayer small puis tiny si échoue
        models_to_try = [model_size]
        if model_size != "small":
            models_to_try.append("small")
        if model_size != "tiny":
            models_to_try.append("tiny")

        last_error = None
        for attempt_model in models_to_try:
            try:
                print(f"[Whisper] Tentative chargement: {attempt_model}...")
                model = _load_whisper_cpu(attempt_model, cpu_threads or (os.cpu_count() or 1))
                if attempt_model != model_size:
                    print(f"[Whisper] ! Modèle {model_size} indisponible, utilisation de {attempt_model}")
                print(f"[Whisper] OK {attempt_model} chargé avec succès")
                break
            except Exception as exc:
                last_error = exc
                print(f"[Whisper] ERR Erreur {attempt_model}: {exc}")

        if model is None:
            raise RuntimeError(
                f"[Whisper] Impossible de charger un modèle Whisper:\n"
                f"  Dernière erreur: {last_error}\n"
                f"\n"
                f"  SOLUTIONS RECOMMANDÉES:\n"
                f"  Vérifiez la connexion Internet, l'espace disque et la mémoire disponible.\n"
                f"  Consultez le journal pour les erreurs de chaque modèle."
            )

    print("[Whisper]  Transcription en cours... (ne ferme pas l'application)")
    words_data = _transcribe_words(model, video_path, on_gpu=using_gpu)

    cache_file.write_text(json.dumps(words_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[Whisper] OK Transcription complète: {len(words_data)} mots horodatés")
    return words_data


def format_transcript_for_agent1(words_data: list[dict], chat_peaks: list[dict]) -> str:
    """Combine transcription horodatée (~10s) et pics d'activité du chat."""
    lines = []
    current_chunk = []
    chunk_start = None

    for item in words_data:
        if chunk_start is None:
            chunk_start = item["start"]
        current_chunk.append(item["word"])
        if item["end"] - chunk_start >= 10.0:
            lines.append(f"[{chunk_start:.1f}s - {item['end']:.1f}s] {' '.join(current_chunk)}")
            current_chunk = []
            chunk_start = None

    if current_chunk and chunk_start is not None:
        end_t = words_data[-1]["end"]
        lines.append(f"[{chunk_start:.1f}s - {end_t:.1f}s] {' '.join(current_chunk)}")

    transcript_block = "\n".join(lines)

    if not chat_peaks:
        return transcript_block

    peak_lines = ["=== PICS D'ACTIVITÉ DU CHAT TWITCH ==="]
    for p in chat_peaks:
        samples = " | ".join(p.get("sample_messages", []))
        peak_lines.append(
            f"- [{p['start_sec']:.1f}s - {p['end_sec']:.1f}s] "
            f"{p['msg_count']} msgs, {p['hype_hits']} mots/emotes hype (score {p['hype_score']}) "
            f"| Exemples : {samples}"
        )

    return f"{transcript_block}\n\n" + "\n".join(peak_lines)


# ==========================================
# ÉTAPE 2 : AGENT 1 (DÉTECTIVE)
# ==========================================
AGENT_1_SYSTEM_PROMPT = """Tu es un éditeur spécialisé dans les formats courts viraux (TikTok, YouTube Shorts, Reels) pour des streamers Twitch.
Analyse la transcription horodatée ainsi que les pics d'activité du chat fournis. Identifie les meilleurs extraits autonomes (entre 20 et 55 secondes) ayant un fort potentiel de rétention.

Critères de sélection :
1. Un "hook" (accroche ou action/réaction immédiate) dès les 3 premières secondes.
2. Une progression claire menant à une chute, un fail, un clutch ou une réaction forte (souvent corrélée à un pic de chat, mais pas uniquement).
3. Compréhensible sans avoir suivi le reste du live.
4. Propose toujours au moins 3 extraits distincts (sans chevauchement) : si aucun moment n'est vraiment viral, choisis les meilleurs moments disponibles et donne-leur un viral_score faible et honnête. Ne renvoie jamais une liste "clips" vide si la vidéo contient du contenu exploitable.

Le viral_score est une note de 0 à 10. Une note inférieure à 7 signifie que le potentiel viral est faible, mais l'extrait doit quand même être proposé pour montage.

Réponds UNIQUEMENT avec un objet JSON valide suivant exactement ce schéma :
{
  "clips": [
    {
      "start_time": 120.0,
      "end_time": 155.0,
      "hook_title": "Titre court et percutant (max 6 mots)",
      "viral_score": 8.5,
      "reason": "Explication courte du potentiel"
    }
  ]
}"""
# FACECAM_CROP est REMPLACÉ par détection automatique dans render_clip_with_ffmpeg


def run_agent_1(prompt_payload_text: str, *, llm_client: OpenAI | None = None, model_name: str | None = None,
                video_duration: float | None = None, gaming_mode: bool = False, min_clips: int = 3) -> list[dict]:
    print("[Agent 1] Sélection des meilleurs moments...")
    count_instruction = (
        f"\nL'utilisateur veut {min_clips} vidéos : propose au moins {min_clips} extraits distincts "
        "(sans chevauchement), en complétant avec les meilleurs moments restants si besoin."
        if min_clips > 3 else ""
    )
    duration_info = (
        f"Durée de la vidéo : {video_duration:.6f} secondes. "
        "Chaque clip doit commencer à 0 seconde ou après et se terminer avant ou à la fin de la vidéo.\n\n"
        if video_duration is not None else ""
    )
    gaming_instruction = (
        "\nEn mode gaming, recherche aussi les actions de jeu décrites dans les paroles, le chat ou "
        "les événements locaux fournis, même sans pic de chat. Pour chaque clip dont le début "
        "d'une action est identifiable, ajoute action_start_time en secondes absolues ; sinon omets ce champ. "
        "Un horodatage de kill n'indique pas forcément le début du combat. "
        "Pour un combat (teamfight, gank, poursuite, solo kill), l'extrait doit couvrir TOUTE la séquence : "
        "commence quelques secondes avant l'engagement et termine seulement quand le combat est résolu "
        "(morts, fuite ou retour au calme), quitte à dépasser 55 secondes (jusqu'à 120 secondes). "
        "Ne coupe jamais un combat en plein milieu. "
        "Ne prétends pas avoir vu la vidéo : seules les données textuelles sont fournies."
        if gaming_mode else ""
    )
    response = chat_completion(
        llm_client if llm_client is not None else client,
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_1_SYSTEM_PROMPT + count_instruction + gaming_instruction},
            {"role": "user", "content": f"{duration_info}Voici les données du stream :\n\n{prompt_payload_text}"},
        ],
    )
    payload = json.loads(response.choices[0].message.content)
    clips = payload.get("clips", [])
    for index, clip in enumerate(clips, start=1):
        if video_duration is not None:
            validate_clip_times(clip, video_duration)
        clip["clip_id"] = f"clip_{index:02d}"
    (WORK_DIR / "agent1_clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    return clips


def preserve_gaming_action_context(clip: dict, video_duration: float) -> None:
    """Limite le clip gaming à trois minutes et conserve le contexte disponible."""
    if "action_start_time" not in clip or clip["action_start_time"] is None:
        clip["end_time"] = min(float(clip["end_time"]), float(clip["start_time"]) + 180.0)
        validate_clip_times(clip, video_duration)
        return
    try:
        if isinstance(clip["action_start_time"], bool):
            raise ValueError("horodatage booléen")
        action_start = float(clip["action_start_time"])
    except (TypeError, ValueError) as exc:
        raise ValueError("Début de l'action gaming invalide.") from exc
    if not math.isfinite(action_start) or not 0 <= action_start < float(clip["end_time"]):
        raise ValueError("Début de l'action gaming hors de l'extrait.")
    end = min(float(clip["end_time"]), action_start + 120.0)
    start = min(float(clip["start_time"]), max(0.0, action_start - 60.0))
    clip["start_time"] = max(0.0, start, end - 180.0)
    clip["end_time"] = end
    validate_clip_times(clip, video_duration)


ACTION_SAMPLE_FPS = 4
ACTION_CONTEXT_SEC = 45.0
ACTION_MAX_BEFORE_SEC = 30.0
ACTION_MAX_AFTER_SEC = 40.0
MAX_GAMING_CLIP_SEC = 180.0


def _ffmpeg_stdout(args: list[str]) -> bytes | None:
    cmd = [FFMPEG, "-v", "error", *args]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and shutil.which("ffmpeg"):
        cmd[0] = shutil.which("ffmpeg")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=_NO_WINDOW)
    return proc.stdout if proc.returncode == 0 else None


def measure_action_activity(video_path: Path, start: float, end: float, camera: dict | None = None):
    """Score d'intensité (mouvement de l'image de jeu + volume sonore) échantillonné à ACTION_SAMPLE_FPS.

    Chaque signal est normalisé par sa médiane sur la fenêtre : 1.0 = niveau habituel autour du clip.
    Retourne None si la vidéo est illisible.
    """
    import numpy as np

    fps, width, height = ACTION_SAMPLE_FPS, 96, 54
    window = ["-ss", f"{start:.3f}", "-t", f"{end - start:.3f}", "-i", str(video_path)]
    raw = _ffmpeg_stdout([*window, "-an", "-vf", f"fps={fps},scale={width}:{height},format=gray",
                          "-f", "rawvideo", "-"])
    count = len(raw) // (width * height) if raw else 0
    if count < 3:
        return None
    frames = np.frombuffer(raw[:count * width * height], np.uint8).reshape(count, height, width).astype(np.float32)
    if camera:
        # La webcam bouge en permanence : elle ne doit pas compter comme de l'action en jeu
        x0, y0 = int(camera["cam_x"] * width / 1920), int(camera["cam_y"] * height / 1080)
        x1 = int(math.ceil((camera["cam_x"] + camera["cam_w"]) * width / 1920))
        y1 = int(math.ceil((camera["cam_y"] + camera["cam_h"]) * height / 1080))
        frames[:, y0:y1, x0:x1] = 0
    motion = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    motion = np.concatenate([motion[:1], motion])
    score = motion / max(float(np.median(motion)), 1e-6)

    rate = 8000
    pcm = _ffmpeg_stdout([*window, "-vn", "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"])
    if pcm:
        samples = np.frombuffer(pcm[:len(pcm) // 2 * 2], np.int16).astype(np.float32)
        step = rate // fps
        blocks = min(count, len(samples) // step)
        if blocks >= 3:
            rms = np.sqrt((samples[:blocks * step].reshape(blocks, step) ** 2).mean(axis=1))
            loudness = np.ones(count, np.float32)
            loudness[:blocks] = rms / max(float(np.median(rms)), 1e-6)
            score = 0.6 * score + 0.4 * loudness
    kernel = np.ones(3 * fps) / (3 * fps)
    return np.convolve(score, kernel, mode="same").tolist()


def find_action_runs(scores: list[float], fps: float = ACTION_SAMPLE_FPS, threshold: float = 1.25,
                     max_gap: float = 4.0, min_length: float = 3.0, min_peak: float = 1.6) -> list[tuple[float, float]]:
    """Séquences d'action (en secondes relatives) : score au-dessus du seuil, trous courts fusionnés."""
    runs = []
    begin = None
    for index, value in enumerate([*scores, 0.0]):
        if value >= threshold and begin is None:
            begin = index
        elif value < threshold and begin is not None:
            if runs and (begin - runs[-1][1]) / fps <= max_gap:
                runs[-1] = (runs[-1][0], index)
            else:
                runs.append((begin, index))
            begin = None
    return [(a / fps, b / fps) for a, b in runs
            if (b - a) / fps >= min_length and max(scores[a:b]) >= min_peak]


def extend_clip_to_action(clip: dict, runs: list[tuple[float, float]], video_duration: float,
                          max_before: float = ACTION_MAX_BEFORE_SEC, max_after: float = ACTION_MAX_AFTER_SEC,
                          max_length: float = MAX_GAMING_CLIP_SEC) -> list[tuple[float, float]]:
    """Élargit le clip pour ne pas couper une séquence d'action en cours à son début ou à sa fin.

    `runs` est en secondes absolues. Retourne les séquences d'action contenues dans le clip final.
    """
    start, end = float(clip["start_time"]), float(clip["end_time"])
    new_start, new_end = start, end
    for run_start, run_end in runs:
        if run_start < end <= run_end:
            new_end = max(new_end, min(run_end + 1.5, end + max_after, video_duration))
        if run_start <= start < run_end:
            new_start = min(new_start, max(run_start - 2.0, start - max_before, 0.0))
    # La fin du combat est prioritaire sur le contexte avant l'engagement
    new_end = min(new_end, max(end, start + max_length))
    new_start = max(new_start, new_end - max_length)
    clip["start_time"], clip["end_time"] = new_start, new_end
    return [(max(a, new_start), min(b, new_end)) for a, b in runs if a < new_end and b > new_start]


def snap_clip_to_speech(clip: dict, words: list[dict], video_duration: float, max_shift: float = 3.0) -> None:
    """Évite de couper une phrase en plein milieu au début ou à la fin du clip."""
    start, end = float(clip["start_time"]), float(clip["end_time"])
    for speech_start, speech_end in _speech_intervals(words):
        if speech_start < start < speech_end and start - speech_start <= max_shift:
            start = max(0.0, speech_start - 0.1)
        if speech_start < end < speech_end and speech_end - end <= max_shift:
            end = min(video_duration, speech_end + 0.3)
    if end - start <= MAX_GAMING_CLIP_SEC:
        clip["start_time"], clip["end_time"] = start, end


def refine_gaming_clip(video_path: Path, clip: dict, words: list[dict], video_duration: float,
                       camera: dict | None = None) -> bool:
    """Ajuste les bornes d'un clip gaming : séquence de combat complète, puis coupe propre sur la parole.

    Retourne False si la vidéo n'a pas pu être analysée (seul l'ajustement sur la parole est appliqué).
    """
    start, end = float(clip["start_time"]), float(clip["end_time"])
    window_start = max(0.0, start - ACTION_CONTEXT_SEC)
    window_end = min(video_duration, end + ACTION_CONTEXT_SEC)
    scores = measure_action_activity(video_path, window_start, window_end, camera)
    analysed = scores is not None
    if analysed:
        runs = [(window_start + a, window_start + b) for a, b in find_action_runs(scores)]
        actions = extend_clip_to_action(clip, runs, video_duration)
        if actions:
            clip["action_intervals"] = [[a, b] for a, b in actions]
    snap_clip_to_speech(clip, words, video_duration)
    validate_clip_times(clip, video_duration)
    return analysed


def resolve_clip_overlaps(clips: list[dict], max_length: float = MAX_GAMING_CLIP_SEC) -> list[dict]:
    """Fusionne (ou à défaut raccourcit) les clips qui se chevauchent après élargissement."""
    result = []
    for clip in sorted(clips, key=lambda item: float(item["start_time"])):
        if result and float(clip["start_time"]) < float(result[-1]["end_time"]):
            previous = result[-1]
            end = max(float(previous["end_time"]), float(clip["end_time"]))
            if end - float(previous["start_time"]) <= max_length:
                best, other = ((clip, previous) if (clip.get("viral_score") or 0) > (previous.get("viral_score") or 0)
                               else (previous, clip))
                merged = dict(best, start_time=previous["start_time"], end_time=end)
                for key in ("protected_game_event", "action_start_time"):
                    if merged.get(key) is None and other.get(key) is not None:
                        merged[key] = other[key]
                actions = (previous.get("action_intervals") or []) + (clip.get("action_intervals") or [])
                if actions:
                    merged["action_intervals"] = actions
                result[-1] = merged
                continue
            clip = dict(clip, start_time=float(previous["end_time"]))
            if float(clip["end_time"]) - float(clip["start_time"]) < 5.0:
                continue
        result.append(clip)
    return result


def keep_action_in_cuts(cuts: list[dict], actions: list[list[float]], clip_start: float,
                        clip_duration: float) -> list[dict]:
    """Réintègre dans les jump cuts les passages d'action (souvent sans parole) que l'IA aurait coupés."""
    intervals = [(float(cut["start"]), float(cut["end"])) for cut in cuts]
    intervals += [(max(0.0, a - clip_start), min(clip_duration, b - clip_start)) for a, b in actions]
    merged = []
    for start, end in sorted(item for item in intervals if item[1] > item[0]):
        if merged and start <= merged[-1][1] + 0.05:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [{"start": start, "end": end} for start, end in merged]


MIN_CLIPS = 3
FALLBACK_CLIP_SEC = 35.0


def ensure_minimum_clips(clips: list[dict], words_data: list[dict], chat_peaks: list[dict] | None,
                         video_duration: float, minimum: int = MIN_CLIPS) -> list[dict]:
    """Complète la sélection de l'IA jusqu'à `minimum` extraits sans chevauchement, même à faible potentiel.

    Les extraits ajoutés sont les fenêtres de 35 s les plus riches en paroles (et en activité du chat).
    """
    clips = list(clips)
    length = min(FALLBACK_CLIP_SEC, video_duration)
    if len(clips) >= minimum or length <= 0:
        return clips

    taken = [(float(c["start_time"]), float(c["end_time"])) for c in clips]
    step = length / 2
    candidates = []
    for i in range(int((video_duration - length) // step) + 1):
        start = i * step
        end = start + length
        spoken = sum(1 for w in words_data if start <= w["start"] < end)
        hype = sum(p.get("hype_score", 0) for p in chat_peaks or []
                   if start <= (p["start_sec"] + p["end_sec"]) / 2 < end)
        candidates.append((spoken + 10 * hype, start))
    candidates.sort(key=lambda item: (-item[0], item[1]))

    used_ids = {c.get("clip_id") for c in clips}
    for _, start in candidates:
        if len(clips) >= minimum:
            break
        end = start + length
        if any(start < t_end and end > t_start for t_start, t_end in taken):
            continue
        number = len(clips) + 1
        while f"clip_{number:02d}" in used_ids:
            number += 1
        clip_id = f"clip_{number:02d}"
        used_ids.add(clip_id)
        taken.append((start, end))
        clips.append({
            "clip_id": clip_id,
            "start_time": start,
            "end_time": end,
            "hook_title": "Extrait de secours",
            "viral_score": 0,
            "reason": "Extrait de complément : moment le plus riche en paroles et en activité du chat.",
        })
    return clips


# ==========================================
# ÉTAPE 3 : AGENT 2 (MONTEUR) + RECHERCHE WEB
# ==========================================
AGENT_2_SYSTEM_PROMPT = """Tu es un monteur vidéo dynamique spécialisé dans le gaming et le divertissement vertical (9:16).
À partir de la transcription mot à mot (en secondes relatives au début du clip, où 0.0 est le début du clip) et des fichiers locaux disponibles, génère la timeline de montage.

Règles strictes :
- Jump cuts : liste les intervalles à conserver dans "cuts_to_keep". Élimine les silences > 0.7s. Si aucun silence notable n'est présent, garde [{"start": 0.0, "end": durée_totale}].
- Zooms : ajoute des entrées dans "zoom_events" (max 1 zoom toutes les 6 secondes).
- Crossfades : indique les coupures à adoucir dans "crossfades" (durée: 0.2-0.5s). Elles produisent des fondus au noir et audio sans raccourcir la timeline.
- Si "continuous_gameplay" est vrai, remplace les trois règles ci-dessus : garde un seul intervalle continu dans "cuts_to_keep", de la préparation immédiate de l'action à la fin de la réaction. Garde le combat et les silences utiles ; retire seulement l'attente avant l'action et les digressions après la réaction. Ne coupe pas une phrase en deux. Laisse "crossfades" et "zoom_events" vides : aucune webcam, priorité à la lisibilité du jeu. Déduis les repères des paroles fournies ; ne prétends pas avoir vu les images.
- Ton avant tout : classe le clip en "serious", "funny" ou "neutral" d'après son titre, sa raison et sa transcription. N'utilise jamais viral_score seul pour décider du ton.
- Overlays (Mèmes & SFX) : zéro overlay est préférable à un overlay qui contredit le ton. Maximum 1 à 2 overlays par clip. Privilégie la pertinence au contexte et au ton. Les listes "available_memes" et "available_sfx" ne contiennent que les fichiers pas encore utilisés dans cette série de clips, triés du moins utilisé au plus utilisé : à pertinence égale, prends le premier. N'utilise jamais deux fois le même mème ni le même son dans un clip.
  1. Choisis un mème uniquement s'il correspond au moment et au ton. Consulte "asset_descriptions" si disponible. Les noms de fichiers sont parfois opaques et ne décrivent pas leur contenu : dans ce cas, ne prétends pas connaître la vidéo et n'utilise pas ce fichier.
  2. Pour une scène sérieuse, dramatique ou émouvante, n'ajoute aucune blague, réaction comique, rire ni bruitage humoristique. Un mème sobre et pertinent est facultatif; sinon, laisse le mème et le son vides.
  3. Pour une scène drôle, choisis une réaction humoristique adaptée; un rire ou un autre SFX comique est facultatif et doit réellement renforcer la blague.
  4. Utilise uniquement un fichier de "available_sfx" dans "sfx_file" (ou ""). Utilise les descriptions fournies, sinon les noms de fichiers; si aucun ne convient au ton, laisse "sfx_file" vide. Ne traite pas un SFX comme une musique de fond.
  5. Utilise uniquement un fichier de "available_memes" dans "meme_file". Si aucun ne correspond, laisse "meme_file" vide ("").
  6. Les positions autorisées sont : "bottom_right", "top_right", "bottom_left" - VARIE les positions aussi.

Réponds UNIQUEMENT avec un JSON valide suivant ce schéma :
{
  "clip_tone": "serious|funny|neutral",
  "cuts_to_keep": [{"start": 0.0, "end": 15.0}],
  "zoom_events": [{"start": 2.0, "end": 4.0, "scale": 1.15, "target": "facecam"}],
  "crossfades": [{"at_cut": 0, "duration": 0.3}],
  "overlays": [
    {
      "time": 5.0,
      "duration": 2.0,
      "meme_file": "<nom exact issu de available_memes, ou vide>",
      "sfx_file": "<nom exact issu de available_sfx, ou vide>",
      "position": "bottom_right"
    }
  ]
}"""


TARGET_LUFS = -14
TARGET_TRUE_PEAK = -1.5
# Marge sous le true peak : le limiteur travaille sur les échantillons, l'encodage AAC ajoute un léger dépassement
TRUE_PEAK_MARGIN_DB = 1.0
SFX_BELOW_VOICE_LU = 4.0
MAX_GAIN_DB = 40.0
_LOUDNESS_CACHE: dict[tuple, float | None] = {}


def _clamp_gain(gain_db: float) -> float:
    # Seule l'amplification est plafonnée, pour ne pas faire ressortir le bruit d'une source presque muette
    return min(MAX_GAIN_DB, gain_db)


def _ffmpeg_stderr(args: list[str]) -> str | None:
    cmd = [FFMPEG, "-hide_banner", "-nostats", *args]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and shutil.which("ffmpeg"):
        cmd[0] = shutil.which("ffmpeg")
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    return proc.stderr.decode("utf-8", errors="replace") if proc.returncode == 0 else None


def _loudness_from_graph(input_args: list[str], filter_parts: list[str], label: str) -> float | None:
    """Sonie intégrée (LUFS) de la sortie `label` du graphe ; None si silence ou mesure impossible."""
    graph = ";".join([*filter_parts, f"{label}loudnorm=I={TARGET_LUFS}:TP={TARGET_TRUE_PEAK}:print_format=json[meter]"])
    stderr = _ffmpeg_stderr([*input_args, "-filter_complex", graph, "-map", "[meter]", "-f", "null", "-"])
    match = re.search(r'"input_i"\s*:\s*"([^"]+)"', stderr or "")
    try:
        value = float(match.group(1)) if match else None
    except ValueError:
        return None
    return value if value is not None and math.isfinite(value) and value > -70 else None


def measure_loudness(path: Path) -> float | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (str(path.resolve()), stat.st_mtime_ns, stat.st_size)
    if key not in _LOUDNESS_CACHE:
        _LOUDNESS_CACHE[key] = _loudness_from_graph(["-i", str(path)], [], "[0:a]")
    return _LOUDNESS_CACHE[key]


def _audio_mix_filters(voice: str | None, sfx: list[tuple[str, int, float]], music: str | None,
                       music_volume: str, duration: float) -> tuple[list[str], str | None]:
    """Graphe de mixage voix + sons de mèmes (gain dB, décalage ms) + musique ; renvoie (filtres, étiquette de sortie)."""
    parts, streams = [], [voice] if voice else []
    for n, (label, delay_ms, gain_db) in enumerate(sfx):
        parts.append(f"{label}volume={gain_db:.2f}dB,adelay={delay_ms}|{delay_ms}[sfx_{n}]")
        streams.append(f"[sfx_{n}]")
    if music:
        parts.append(f"{music}atrim=duration={duration:.3f},asetpts=PTS-STARTPTS,{music_volume}[music]")
        streams.append("[music]")
    if len(streams) <= 1:
        return parts, streams[0] if streams else None
    mix = f"{''.join(streams)}amix=inputs={len(streams)}:duration={'longest' if music else 'first'}:normalize=0"
    if music:
        mix += f",atrim=duration={duration:.3f}"
    parts.append(f"{mix}[mix]")
    return parts, "[mix]"


def _has_audio_stream(video_path: Path) -> bool:
    try:
        with av.open(str(video_path)) as container:
            return bool(container.streams.audio)
    except av.error.FFmpegError:
        return True


def get_available_assets() -> dict[str, list[str]]:
    memes = [f.name for f in MEMES_DIR.iterdir() if f.is_file() and not f.name.startswith(".")]
    sfx = [f.name for f in SFX_DIR.iterdir() if f.is_file() and not f.name.startswith(".")]
    return {"available_memes": memes, "available_sfx": sfx}


def load_asset_descriptions(path: Path) -> dict[str, dict[str, dict[str, str]]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Impossible de lire les descriptions de médias {path} : {exc}") from exc
    if not isinstance(data, dict) or set(data) - {"memes", "sfx", "music"}:
        raise ValueError(f"Descriptions de médias invalides dans {path} : utiliser les sections memes, sfx et music.")
    for kind, entries in data.items():
        if not isinstance(entries, dict):
            raise ValueError(f"Descriptions de médias invalides dans {path} : {kind} doit être un objet.")
        for name, metadata in entries.items():
            if (
                not isinstance(name, str) or not name or Path(name).name != name
                or not isinstance(metadata, dict) or set(metadata) - {"description", "tone"}
                or not isinstance(metadata.get("description", ""), str)
                or metadata.get("tone", "neutral") not in ("serious", "funny", "neutral")
            ):
                raise ValueError(f"Description de média invalide pour {name!r} dans {path}.")
    return data


_HUMOROUS_ASSET_WORDS = frozenset({
    "laug", "laugh", "laughs", "laughing", "laughter", "humor", "humorous",
    "comedy", "comic", "funny", "joke", "jokes", "vine", "boom",
})
_SERIOUS_ASSET_WORDS = frozenset({
    "serious", "dramatic", "drama", "suspense", "tense", "cinematic",
    "emotional", "sad", "somber", "ambient", "ambience", "heartbeat",
})


def _asset_tone(filename: str) -> str:
    words = set(re.findall(r"[a-z0-9]+", filename.lower()))
    if words & _HUMOROUS_ASSET_WORDS:
        return "funny"
    if words & _SERIOUS_ASSET_WORDS:
        return "serious"
    return "unknown"


ASSET_USAGE_FILE = "asset_usage.json"


def load_asset_usage() -> dict[str, dict[str, int]]:
    """Nombre d'utilisations de chaque mème et son de mème sur les vidéos précédentes."""
    try:
        data = json.loads((WORK_DIR / ASSET_USAGE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    usage = {}
    for kind in ("memes", "sfx"):
        entries = data.get(kind) if isinstance(data, dict) else None
        usage[kind] = {str(name): count for name, count in entries.items()
                       if isinstance(count, int) and count > 0} if isinstance(entries, dict) else {}
    return usage


def record_asset_usage(plan: dict) -> None:
    usage = load_asset_usage()
    for overlay in plan.get("overlays", []):
        for kind, key in (("memes", "meme_file"), ("sfx", "sfx_file")):
            name = str(overlay.get(key) or "").strip()
            if name:
                usage[kind][name] = usage[kind].get(name, 0) + 1
    try:
        WORK_DIR.mkdir(parents=True, exist_ok=True)
        (WORK_DIR / ASSET_USAGE_FILE).write_text(json.dumps(usage, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as exc:
        print(f"[Overlay] WARN Historique des mèmes non enregistré : {exc}")


def rotate_assets(available: list[str], used: set[str], last: set[str], history: dict[str, int]) -> list[str]:
    """Fichiers proposés au monteur IA : ceux pas encore utilisés dans la session, du moins au plus utilisé.

    Quand toute la bibliothèque a servi, un nouveau cycle commence sans reprendre ceux du clip précédent.
    """
    fresh = [name for name in available if name not in used]
    if not fresh:
        used.clear()
        fresh = [name for name in available if name not in last] or list(available)
    return sorted(fresh, key=lambda name: (history.get(name, 0), name))


# ==========================================
# ÉTAPE 4 : SOUS-TITRES & RENDU FFMPEG
# ==========================================

def run_agent_2(clip_info: dict, words_data: list[dict], assets: dict, used_assets: dict | None = None,
                llm_client: OpenAI | None = None, model_name: str | None = None,
                *, disable_memes: bool = False, disable_sfx: bool = False,
                continuous_gameplay: bool = False) -> dict:
    start_t = float(clip_info["start_time"])
    end_t = float(clip_info["end_time"])
    duration = round(end_t - start_t, 2)

    if disable_memes:
        assets = {**assets, "available_memes": []}
    if disable_sfx:
        assets = {**assets, "available_sfx": []}
    if used_assets is not None:
        history = used_assets.get("history") or {}
        assets = {
            **assets,
            **{
                f"available_{kind}": rotate_assets(
                    assets.get(f"available_{kind}", []),
                    used_assets.setdefault(kind, set()),
                    used_assets.get(f"last_{kind}", set()),
                    history.get(kind, {}),
                )
                for kind in ("memes", "sfx")
            },
        }

    relative_words = [
        {
            "word": w["word"],
            "start": round(w["start"] - start_t, 2),
            "end": round(w["end"] - start_t, 2),
        }
        for w in words_data
        if w["end"] >= start_t and w["start"] <= end_t
    ]

    descriptions = load_asset_descriptions(ASSET_DESCRIPTIONS_PATH)
    descriptions = {
        kind: {name: details for name, details in descriptions.get(kind, {}).items()
               if name in assets.get(f"available_{kind}", [])}
        for kind in ("memes", "sfx", "music")
    }

    music_enabled = "available_music" in assets
    user_content = json.dumps(
        {
            "clip_duration_sec": duration,
            "hook_title": clip_info.get("hook_title", ""),
            "clip_reason": clip_info.get("reason", ""),
            "viral_score": clip_info.get("viral_score", 7.0),
            "continuous_gameplay": continuous_gameplay,
            "words": relative_words,
            "assets": assets,
            "asset_descriptions": descriptions,
        },
        ensure_ascii=False,
    )

    response = chat_completion(
        llm_client if llm_client is not None else client,
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.7,  # Augmente temperature pour plus de variete
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_2_SYSTEM_PROMPT + (
                '\nLa musique de fond est facultative. Ajoute au JSON "music_file" avec un nom exact '
                'de "available_music" adapté au ton et au contexte, ou "" si aucun ne convient. '
                'Utilise les descriptions lorsqu’elles existent.' if music_enabled else ""
            ) + (
                '\nLes mèmes sont désactivés : laisse toujours "meme_file" vide. '
                'Les bruitages restent autorisés.' if disable_memes and not disable_sfx else ""
                            ) + (
                                '\nLes sons de mèmes sont désactivés : laisse toujours "sfx_file" vide.' if disable_sfx else ""
            )},
            {"role": "user", "content": user_content},
        ],
    )
    plan = json.loads(response.choices[0].message.content)
    plan.setdefault("cuts_to_keep", [{"start": 0.0, "end": duration}])
    plan["cuts_to_keep"] = _clamp_cut_overshoot(plan["cuts_to_keep"], duration)
    plan.setdefault("zoom_events", [])
    plan.setdefault("crossfades", [])
    plan.setdefault("overlays", [])
    plan.setdefault("clip_tone", "neutral")

    if continuous_gameplay:
        cuts = plan["cuts_to_keep"]
        validate_cut_times(cuts, end_t - start_t)
        if len(cuts) > 1:
            print("[Gameplay] Coupes internes retirées pour conserver l'action et la réaction.")
        selected = {
            "start_time": start_t + min(float(cut["start"]) for cut in cuts),
            "end_time": min(end_t, start_t + max(float(cut["end"]) for cut in cuts)),
        }
        snap_clip_to_speech(selected, words_data, end_t, max_shift=1.5)
        plan["cuts_to_keep"] = [{
            "start": max(0.0, selected["start_time"] - start_t),
            "end": selected["end_time"] - start_t,
        }]
        plan["crossfades"] = []
        plan["zoom_events"] = []

    music = plan.get("music_file", "")
    if not music_enabled:
        plan.pop("music_file", None)
    elif not isinstance(music, str) or music not in assets["available_music"]:
        if music:
            print(f"[Musique] Choix non disponible ignoré : {music}")
        else:
            print("[Musique] Aucune musique adaptée proposée pour ce clip.")
        plan["music_file"] = ""
    else:
        music_tone = descriptions["music"].get(music, {}).get("tone", _asset_tone(music))
        if plan["clip_tone"] in ("serious", "funny") and music_tone != plan["clip_tone"]:
            print(f"[Musique] Ton incompatible ou non identifiable : {music}")
            plan["music_file"] = ""

    chosen = {"memes": set(), "sfx": set()}
    for overlay in plan.get("overlays", []):
        overlay.pop("search_meme_query", None)
        if disable_memes:
            overlay["meme_file"] = ""
        if disable_sfx:
            overlay["sfx_file"] = ""
        meme = overlay.get("meme_file", "").strip()
        sfx = overlay.get("sfx_file", "").strip()

        if meme and meme not in assets.get("available_memes", []):
            print(f"[Overlay] Mème déjà utilisé ou absent de la bibliothèque, ignoré : {meme}")
            overlay["meme_file"] = ""
            meme = ""
        if sfx and sfx not in assets.get("available_sfx", []):
            print(f"[Overlay] Son déjà utilisé ou absent de la bibliothèque, ignoré : {sfx}")
            overlay["sfx_file"] = ""
            sfx = ""
        if meme in chosen["memes"]:
            print(f"[Overlay] Mème en double dans le clip, ignoré : {meme}")
            overlay["meme_file"] = ""
            meme = ""
        if sfx in chosen["sfx"]:
            print(f"[Overlay] Son en double dans le clip, ignoré : {sfx}")
            overlay["sfx_file"] = ""
            sfx = ""

        if plan["clip_tone"] in ("serious", "funny") and meme:
            meme_tone = descriptions["memes"].get(meme, {}).get("tone", _asset_tone(meme))
            if meme_tone in ("serious", "funny") and meme_tone != plan["clip_tone"]:
                print(f"[Ton] Meme incompatible ignoré ({plan['clip_tone']}) : {meme}")
                overlay["meme_file"] = ""
                meme = ""

        sfx_tone = descriptions["sfx"].get(sfx, {}).get("tone", _asset_tone(sfx))
        if plan["clip_tone"] in ("serious", "funny") and sfx and sfx_tone != plan["clip_tone"]:
            print(f"[Ton] SFX incompatible ou non identifiable ignoré ({plan['clip_tone']}) : {sfx}")
            overlay["sfx_file"] = ""
            sfx = ""

        if meme:
            chosen["memes"].add(meme)
        if sfx:
            chosen["sfx"].add(sfx)

    if used_assets is not None:
        for kind in ("memes", "sfx"):
            used_assets[kind].update(chosen[kind])
            used_assets[f"last_{kind}"] = chosen[kind]
    return plan


# ==========================================
# ÉTAPE 4 : SOUS-TITRES & RENDU FFMPEG
# ==========================================
def format_ass_time(seconds: float) -> str:
    centiseconds = round(max(0.0, seconds) * 100)
    hours, remainder = divmod(centiseconds, 360000)
    minutes, remainder = divmod(remainder, 6000)
    seconds, fraction = divmod(remainder, 100)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{fraction:02d}"


class _SubtitleWord(NamedTuple):
    text: str
    start: int
    end: int


def _subtitle_words(words_data: list[dict], clip_start: float, clip_end: float) -> list[_SubtitleWord]:
    words: list[_SubtitleWord] = []
    for item in sorted(words_data, key=lambda word: word["start"]):
        if item["start"] >= clip_end or (item["start"] < clip_start and item["end"] <= clip_start):
            continue
        text = re.sub(r"[\\{}]", "", " ".join(item["word"].split()))
        if not text:
            continue
        start = round((max(clip_start, item["start"]) - clip_start) * 100)
        end = round((min(clip_end, item["end"]) - clip_start) * 100)
        if all(char in ".,!?;:%…)]" for char in text):
            if words and start - words[-1].end <= 45:
                previous = words[-1]
                space = "\u00a0" if text[0] in "!?;:%" else ""
                words[-1] = previous._replace(text=previous.text + space + text)
        elif words and text.startswith(("'", "’")) and start - words[-1].end <= 45:
            previous = words[-1]
            words[-1] = previous._replace(text=previous.text + text, end=max(previous.end, end))
        else:
            words.append(_SubtitleWord(text, start, end))
    return words


def _highlight_subtitle_word(word: _SubtitleWord, group_start: int, group_end: int, next_start: int) -> str:
    start = (word.start - group_start) * 10
    end = (min(word.end, next_start, group_end) - group_start) * 10
    if end <= start:
        return word.text
    # ASS \k colors upcoming words, so set the color only within this word's measured interval.
    yellow = r"\1c&H4DD8FF&"
    on = yellow if start == 0 else rf"\t({start - 1},{start},{yellow})"
    off = rf"\t({end - 1},{end},\1c&HFFFFFF&)" if end < (group_end - group_start) * 10 else ""
    return f"{{{on}{off}}}{word.text}{{\\1c&HFFFFFF&}}"


def _subtitle_style(reaction: bool, near_split: bool) -> tuple[str, int, int, int]:
    font, size, outline = ("Arial Black", 98, 9) if reaction else ("Arial", 68, 4)
    margin = 810 if near_split else enhancements.SUBTITLE_BOTTOM_MARGIN
    return font, size, outline, margin


def subtitle_band(*, reaction: bool = False, near_split: bool = False) -> tuple[int, int]:
    """Zone verticale (haut, bas) que peuvent occuper deux lignes de sous-titres animés sur la toile 1080x1920."""
    _, size, outline, margin = _subtitle_style(reaction, near_split)
    baseline = 1920 - margin
    # Deux lignes, interligne ~1.2 et marge pour l'effet « pop » qui agrandit brièvement le texte
    return baseline - round(2 * size * 1.2 * 1.15) - outline, baseline + outline + 2


def _map_words_to_cuts(words_data: list[dict], base_start: float, cuts: list[dict]) -> list[dict]:
    """Place les mots sur la timeline montée ; une élision coupée par le début d'un segment
    (« c » hors du clip, « 'est » dedans) récupère le mot qui la précède."""
    mapped = []
    previous, previous_kept = None, False
    for word in words_data:
        intervals = _map_interval_to_cuts(
            float(word["start"]) - base_start, float(word["end"]) - base_start, cuts, include_points=True
        )
        text = word["word"]
        if (intervals and previous is not None and not previous_kept
                and text.strip().startswith(("'", "’"))
                and float(word["start"]) - float(previous["end"]) <= 0.45):
            text = previous["word"].strip() + text.strip()
        mapped.extend({"word": text, "start": start, "end": end} for start, end in intervals)
        previous, previous_kept = word, bool(intervals)
    mapped.sort(key=lambda item: item["start"])
    return mapped


def build_ass_subtitles(words_data: list[dict], clip_start: float, clip_end: float, ass_path: Path,
                        animation: str = "", *, reaction: bool = False, near_split: bool = False) -> None:
    """Génère des sous-titres lisibles sur une toile verticale 1080x1920."""
    font, size, outline, margin = _subtitle_style(reaction, near_split)
    header = f"""[Script Info]
Title: OnaVideoMaker Clip
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font},{size},&H00FFFFFF,&H004DD8FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,{outline},2,2,100,100,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    words = _subtitle_words(words_data, clip_start, clip_end)
    if reaction:
        words = [word._replace(text=word.text.upper()) for word in words]
    clip_end_cs = round((clip_end - clip_start) * 100)
    min_read_cs, max_chars, max_words = (38, 22, 2) if reaction else (60, 36, 6)
    min_anim_cs = 24 if reaction else 45
    events = []
    i = 0
    while i < len(words):
        start = words[i].start
        spoken_end = words[i].end
        length = len(words[i].text)
        j = i + 1
        while j < len(words):
            word = words[j]
            new_length = length + len(word.text) + 1
            if word.start != words[j - 1].start and (
                word.start - spoken_end > 45 or word.start - start > 220 or new_length > max_chars or j - i >= max_words
                or (word.start - start >= min_read_cs
                    and (reaction or words[j - 1].text.endswith((".", "!", "?", "…"))))
            ):
                break
            length = new_length
            spoken_end = max(spoken_end, word.end)
            j += 1

        next_start = words[j].start if j < len(words) else clip_end_cs
        end = min(next_start, clip_end_cs, max(spoken_end, start + min_read_cs))
        if end > start:
            text = " ".join(
                _highlight_subtitle_word(words[k], start, end, words[k + 1].start if k + 1 < j else end)
                for k in range(i, j)
            )
            anim_tags = enhancements.subtitle_animation_tags(animation) if end - start >= min_anim_cs else ""
            events.append(f"Dialogue: 0,{format_ass_time(start / 100)},{format_ass_time(end / 100)},"
                          f"Default,,0,0,0,,{anim_tags}{text}")
        i = j

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def get_overlay_coords(position: str, meme_w: int = 640, meme_h: int = 480,
                       avoid_band: tuple[int, int] | None = None) -> tuple[str, str]:
    """Retourne les expressions FFmpeg (x, y) sur une toile 1080x1920 avec safe margins.

    avoid_band (haut, bas) : zone des sous-titres que le mème ne doit pas recouvrir ; le mème est
    alors placé juste au-dessus, ou en dessous s'il n'y a pas la place au-dessus.
    """
    safe_margin_x = 60  # Margin pour notifications OS
    safe_margin_y = 100  # Margin pour icônes/barres

    positions = {
        # Coin inférieur droit (position par défaut, plus visible)
        "bottom_right": (f"W-w-{safe_margin_x}", f"H-h-{safe_margin_y}"),
        # Coin supérieur droit
        "top_right": (f"W-w-{safe_margin_x}", f"{safe_margin_y}"),
        # Coin inférieur gauche
        "bottom_left": (f"{safe_margin_x}", f"H-h-{safe_margin_y}"),
        # Coin supérieur gauche
        "top_left": (f"{safe_margin_x}", f"{safe_margin_y}"),
        # Centre vertical, droit
        "center_right": (f"W-w-{safe_margin_x}", "(H-h)/2"),
        # Centre vertical, gauche
        "center_left": (f"{safe_margin_x}", "(H-h)/2"),
        # Centre complet (moins recommandé, peut couvrir le texte)
        "center": ("(W-w)/2", "(H-h)/2"),
    }
    x, y = positions.get(position, positions["bottom_right"])
    if avoid_band is None:
        return x, y
    top, bottom = avoid_band
    gap = 24
    y = (f"if(gt({y}+h,{top})*lt({y},{bottom}),"
         f"if(gte({top - gap}-h,{safe_margin_y}),{top - gap}-h,min({bottom + gap},H-h)),{y})")
    return x, y


def get_overlay_xy(overlay: dict, avoid_band: tuple[int, int] | None = None) -> tuple[str, str]:
    coordinates = overlay.get("position_xy")
    if coordinates is None:
        return get_overlay_coords(overlay.get("position", "bottom_right"), avoid_band=avoid_band)
    if not isinstance(coordinates, dict):
        raise ValueError("Position du mème invalide.")
    x, y = coordinates.get("x"), coordinates.get("y")
    if (isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, (int, float))
            or not isinstance(y, (int, float)) or not math.isfinite(x) or not math.isfinite(y)
            or not (0 <= x <= 1 and 0 <= y <= 1)):
        raise ValueError("Position du mème invalide : les coordonnées doivent être comprises entre 0 et 1.")
    return f"(W-w)*{x:.6f}", f"(H-h)*{y:.6f}"


def _merge_with_crossfades(part_files: list[Path], output_path: Path, crossfades: list[dict], expected_duration: float) -> None:
    """Fusionne les segments vidéo avec des transitions crossfade en appliquant des filtres fade."""
    if not part_files:
        return

    if len(part_files) == 1:
        import shutil
        shutil.copy2(part_files[0], output_path)
        return

    n_inputs = len(part_files)

    # Map crossfade locations: at_cut N means segment N fades out and segment N+1 fades in
    crossfade_durations = {}
    for cf in crossfades:
        at_cut = int(cf["at_cut"])
        duration = max(0.1, min(0.5, float(cf.get("duration", 0.3))))
        if 0 <= at_cut < n_inputs - 1:
            crossfade_durations[at_cut] = duration

    inputs = []
    for pf in part_files:
        inputs.extend(["-i", str(pf)])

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

        part_duration = get_video_duration(part_files[i])
        filter_expr = f"[{i}:v]setpts=PTS-STARTPTS"
        if fade_duration_in > 0.001:
            filter_expr += f",fade=t=in:st=0:d={min(fade_duration_in, part_duration / 2):.3f}"
        if fade_duration_out > 0.001:
            fade_out = min(fade_duration_out, part_duration / 2)
            filter_expr += f",fade=t=out:st={part_duration - fade_out:.3f}:d={fade_out:.3f}"
        filter_expr += f"[v{i}]"
        filter_parts.append(filter_expr)
        audio_filter = f"[{i}:a]asetpts=PTS-STARTPTS"
        if fade_duration_in > 0.001:
            audio_filter += f",afade=t=in:st=0:d={min(fade_duration_in, part_duration / 2):.3f}"
        if fade_duration_out > 0.001:
            audio_filter += f",afade=t=out:st={part_duration - fade_out:.3f}:d={fade_out:.3f}"
        filter_parts.append(audio_filter + f"[a{i}]")

    concat_expr = "".join(f"[v{i}]" for i in range(n_inputs))
    concat_expr += f"concat=n={n_inputs}:v=1:a=0[vout]"
    filter_parts.append(concat_expr)

    audio_expr = "".join(f"[a{i}]" for i in range(n_inputs))
    audio_expr += f"concat=n={n_inputs}:v=0:a=1[aout]"
    filter_parts.append(audio_expr)

    full_filter = ";".join(filter_parts)

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", full_filter,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    run_ffmpeg(cmd)
    print("[Crossfades] Segments fusionnés avec transitions")



def render_clip_with_ffmpeg(
    source_video: Path,
    clip_info: dict,
    plan: dict,
    words_data: list[dict],
    output_path: Path,
    detected_camera: dict | None = None,
    *,
    mode: str = "gaming",
    gameplay_layout: bool = False,
) -> None:
    """Découpe les segments, télécharge les mèmes web si besoin, applique zooms/effets et exporte en 9:16.

    gameplay_layout : jeu entier centré sur fond flou, sans zone webcam (source sans caméra).
    """
    if mode not in ("gaming", "normal"):
        raise ValueError(f"Mode de montage inconnu : {mode}")
    if gameplay_layout:
        mode = "normal"
    clip_id = clip_info["clip_id"]
    validate_clip_times(clip_info, get_video_duration(source_video))
    base_start = float(clip_info["start_time"])
    expected_duration = validate_cut_times(
        plan.get("cuts_to_keep"), float(clip_info["end_time"]) - base_start
    )
    clip_work_dir = WORK_DIR / clip_id
    clip_work_dir.mkdir(parents=True, exist_ok=True)

    # Détecte la webcam si elle n'a pas été fournie
    if mode == "gaming" and detected_camera is None:
        print(f"[Camera Detection] Détection automatique de la caméra en cours pour {clip_id}...")
        detected_camera = detect_facecam(source_video)
        if detected_camera:
            print(f"[Camera Detection] Caméra trouvée: position ({detected_camera['cam_x']}, {detected_camera['cam_y']}), "
                  f"taille {detected_camera['cam_w']}x{detected_camera['cam_h']}")
        else:
            print("[Camera Detection] Pas de caméra détectée : mise en page gameplay plein cadre")
            mode, gameplay_layout = "normal", True

    # 1. Découper chaque segment de jump-cut et le concaténer
    part_files = []
    for idx, seg in enumerate(plan["cuts_to_keep"]):
        seg_start = base_start + float(seg["start"])
        seg_dur = float(seg["end"]) - float(seg["start"])
        part_path = clip_work_dir / f"part_{idx:02d}.mp4"

        cmd_part = [
            "ffmpeg", "-y",
            "-ss", f"{seg_start:.3f}",
            "-t", f"{seg_dur:.3f}",
            "-i", str(source_video),
            # Whisper transcrit la première piste audio, pas la piste déclarée par défaut.
            "-map", "0:V:0", "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "fast", "-crf", "16",
            "-c:a", "aac", "-b:a", "192k",
            str(part_path),
        ]
        run_ffmpeg(cmd_part)
        part_files.append(part_path)

    merged_raw = clip_work_dir / "merged_raw.mp4"
    crossfades = plan.get("crossfades", [])

    if crossfades and len(part_files) > 1:
        print(f"[Crossfades] Application de {len(crossfades)} transition(s) crossfade...")
        _merge_with_crossfades(part_files, merged_raw, crossfades, expected_duration)
    else:
        concat_list_file = clip_work_dir / "concat.txt"
        concat_list_file.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n",
            encoding="utf-8",
        )
        run_ffmpeg([
            "ffmpeg", "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(concat_list_file),
            "-c", "copy",
            str(merged_raw),
        ])

    # 1b. Style visuel optionnel (stabilisation avant recadrage)
    enh_preset = enhancements.get_preset(ENHANCEMENT_PRESET)
    gameplay_only = gameplay_layout or (mode == "normal" and ENHANCEMENT_PRESET == "gaming")
    reaction = "facecam_height" in enh_preset
    reaction_split = reaction and mode == "gaming"
    source_height = get_video_height(source_video)
    if enh_preset:
        print(f"[Style] Preset « {ENHANCEMENT_PRESET} » : {enhancements.get_enhancement_summary(enh_preset)}")
    if enh_preset.get("stabilization"):
        stabilized = clip_work_dir / "merged_stab.mp4"
        if enhancements.stabilize_video(run_ffmpeg, merged_raw, stabilized, clip_work_dir, frame_height=source_height):
            stabilized.replace(merged_raw)

    # 2. Générer le fichier de sous-titres .ass
    ass_path = clip_work_dir / "subs.ass"
    cuts = plan["cuts_to_keep"]
    mapped_words = _map_words_to_cuts(words_data, base_start, cuts)
    build_ass_subtitles(mapped_words, 0.0, expected_duration, ass_path,
                        animation=enh_preset.get("animated_subs", ""), reaction=reaction, near_split=reaction_split)
    ass_escaped = ass_path.as_posix().replace(":", "\\:")

    # 3. Préparer les entrées FFmpeg (vidéo source + mèmes locaux ou web + SFX) - v1.2.0 Fix MP4 memes
    inputs = ["-i", str(merged_raw)]
    input_idx = 1

    music_idx = None
    music_name = plan.get("music_file", "")
    if music_name:
        if not isinstance(music_name, str):
            raise ValueError("Nom de fichier de musique invalide.")
        music_path = _resolve_asset_path(MUSIC_DIR, music_name, "Musique")
        if not music_path.is_file():
            raise ValueError(f"Musique introuvable : {music_name}")
        music_input = ["-stream_loop", "-1", "-t", f"{expected_duration:.3f}", "-i", str(music_path)]
        inputs.extend(music_input)
        music_idx = input_idx
        input_idx += 1

    valid_overlays = []
    for ov in plan.get("overlays", []):
        overlay_time = float(ov.get("time", 0.0))
        overlay_duration = max(0.3, float(ov.get("duration", 2.0)))
        if "timeline_time" in ov:
            start_t = float(ov["timeline_time"])
            end_t = start_t + overlay_duration
            if not (math.isfinite(start_t) and math.isfinite(end_t)
                    and 0 <= start_t < end_t <= expected_duration + 0.001):
                raise ValueError("Placement du mème hors de la durée du clip final.")
        else:
            mapped_overlay = _map_interval_to_cuts(overlay_time, overlay_time + overlay_duration, cuts)
            if not mapped_overlay or not any(float(cut["start"]) <= overlay_time < float(cut["end"]) for cut in cuts):
                print(f"[Overlay] Ignore : debut hors des segments conserves ({overlay_time:.2f}s)")
                continue
            start_t, end_t = mapped_overlay[0]
        meme_name = ov.get("meme_file", "").strip()
        sfx_name = ov.get("sfx_file", "").strip()
        meme_path = _resolve_asset_path(MEMES_DIR, meme_name, "Mème") if meme_name else None
        sfx_path = _resolve_asset_path(SFX_DIR, sfx_name, "Bruitage") if sfx_name else None

        meme_idx = None
        if meme_path and meme_path.exists() and meme_path.is_file():
            if meme_path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                inputs.extend(["-loop", "1", "-i", str(meme_path)])
            else:
                inputs.extend(["-stream_loop", "-1", "-i", str(meme_path)])
            meme_idx = input_idx
            input_idx += 1
            print(f"[Overlay] Meme: {meme_path.name}")
        elif meme_name:
            print(f"[Overlay] WARN Meme introuvable: {meme_name}")

        sfx_idx = None
        if sfx_path and sfx_path.exists() and sfx_path.is_file():
            inputs.extend(["-i", str(sfx_path)])
            sfx_idx = input_idx
            input_idx += 1
        elif sfx_name:
            print(f"[Overlay] WARN SFX introuvable: {sfx_name}")

        if meme_idx is not None or sfx_idx is not None:
            valid_overlays.append({
                "time": start_t,
                "duration": end_t - start_t,
                "position": ov.get("position", "bottom_right"),
                "position_xy": ov.get("position_xy"),
                "meme_idx": meme_idx,
                "sfx_idx": sfx_idx,
                "sfx_path": sfx_path if sfx_idx is not None else None,
            })

    # 4. Construire le graphe de filtres vidéo (Cadrage 9:16 + Zooms + Mèmes + Sous-titres)

    # Appliquer color grading automatique (enhancement)
    color_enhance = "eq=brightness=0.01:contrast=1.03:saturation=1.04"

    cam_zoom_expr = "1.0"
    game_zoom_expr = "1.0"
    accent_times = []
    for z in plan.get("zoom_events", []):
        z_start = float(z.get("start", 0.0))
        z_end = float(z.get("end", 0.0))

        # Validation des zooms
        if not (0 <= z_start < z_end):
            print(f"[Validation] WARN  Zoom invalide ignoré: start={z_start}, end={z_end}")
            continue
        scale = min(1.35, max(1.0, float(z.get("scale", 1.12))))
        target = z.get("target", "facecam")
        for mapped_start, mapped_end in _map_interval_to_cuts(z_start, z_end, cuts):
            if scale > 1.0:
                accent_times.append(mapped_start)
            if target == "gameplay" or mode == "normal":
                game_zoom_expr = f"if(between(t,{mapped_start:.3f},{mapped_end:.3f}),{scale:.2f},{game_zoom_expr})"
            else:
                cam_zoom_expr = f"if(between(t,{mapped_start:.3f},{mapped_end:.3f}),{scale:.2f},{cam_zoom_expr})"

    cam_height = enh_preset.get("facecam_height", enhancements.DEFAULT_FACECAM_HEIGHT)
    game_height = 1920 - cam_height if mode == "gaming" else 1920
    cam_zoom = (f",scale=w='trunc(iw*({cam_zoom_expr})/2)*2':h='trunc(ih*({cam_zoom_expr})/2)*2':eval=frame,"
                f"crop=1080:{cam_height}:(iw-ow)/2:(ih-oh)/2") if cam_zoom_expr != "1.0" else ""
    game_zoom = (f",scale=w='trunc(iw*({game_zoom_expr})/2)*2':h='trunc(ih*({game_zoom_expr})/2)*2':eval=frame,"
                 f"crop=1080:{game_height}:(iw-ow)/2:(ih-oh)/2") if game_zoom_expr != "1.0" else ""
    
    # Utilise la détection de caméra ou les coordonnées par défaut
    if detected_camera:
        facecam_crop_spec = (
            f"iw*{detected_camera['cam_w'] / 1920:.6f}:ih*{detected_camera['cam_h'] / 1080:.6f}:"
            f"iw*{detected_camera['cam_x'] / 1920:.6f}:ih*{detected_camera['cam_y'] / 1080:.6f}"
        )
    else:
        facecam_crop_spec = FACECAM_CROP
    
    # Source basse définition (< 720p) : agrandissement Lanczos + léger renforcement des contours
    sharpen = "unsharp=5:5:0.6:5:5:0.0," if source_height < 720 else ""

    if mode == "gaming":
        filter_parts = [
            f"[0:v]crop={_clamped_crop(facecam_crop_spec)},"
            f"scale=1080:{cam_height}:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:{cam_height}{cam_zoom},"
            f"{sharpen}{color_enhance},setsar=1[cam]",
            f"[0:v]crop={_clamped_crop(GAMEPLAY_CROP)},"
            f"scale=1080:{game_height}:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:{game_height}{game_zoom},"
            f"{sharpen}{color_enhance},setsar=1[game]",
            "[cam][game]vstack=inputs=2[base_v]",
        ]
    elif gameplay_only:
        filter_parts = [
            "[0:v]split[wide][backdrop]",
            f"[wide]scale=1080:1920:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos,"
            f"setsar=1,{sharpen}{color_enhance}[game]",
            "[backdrop]scale=180:320:force_original_aspect_ratio=increase:flags=bilinear,"
            "crop=180:320,boxblur=12,scale=1080:1920,setsar=1,eq=brightness=-0.16:saturation=0.75[back]",
            "[back][game]overlay=(W-w)/2:(H-h)/2[base_v]",
        ]
    else:
        filter_parts = [
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop=1080:1920{game_zoom},{sharpen}{color_enhance},setsar=1[base_v]"
        ]

    current_v = "base_v"
    style_filter = enhancements.build_video_filter(enh_preset, duration=expected_duration, accent_times=accent_times)
    if style_filter:
        filter_parts.append(f"[base_v]{style_filter}[base_styled]")
        current_v = "base_styled"
    meme_w, meme_h = 720, 540
    sub_band = subtitle_band(reaction=reaction, near_split=reaction_split)
    for idx, ov in enumerate(valid_overlays):
        if ov["meme_idx"] is not None:
            x_expr, y_expr = get_overlay_xy(ov, avoid_band=sub_band)
            start_t = ov["time"]
            end_t = start_t + ov["duration"]
            duration = ov["duration"]
            m_scaled = f"m_scaled_{idx}"
            next_v = f"v_ov_{idx}"

            fade_duration = min(0.15, duration * 0.3)
            filter_parts.append(
                f"[{ov['meme_idx']}:v]scale={meme_w}:{meme_h}:force_original_aspect_ratio=decrease,"
                f"setsar=1,format=rgba,setpts=PTS-STARTPTS,"
                f"fade=t=in:st=0:d={fade_duration:.3f}:alpha=1,"
                f"fade=t=out:st={duration-fade_duration:.3f}:d={fade_duration:.3f}:alpha=1,"
                f"setpts=PTS+{start_t:.3f}/TB[{m_scaled}];"
                f"[{current_v}][{m_scaled}]overlay=x='{x_expr}':y='{y_expr}':enable='between(t,{start_t:.3f},{end_t:.3f})':shortest=1[{next_v}]"
            )
            current_v = next_v

    filter_parts.append(f"[{current_v}]subtitles='{ass_escaped}'[vout]")

    # 5. Mixage audio : voix + sons de mèmes calés sur le niveau de la voix + musique,
    #    puis gain mesuré sur le mixage réel pour atteindre TARGET_LUFS sans saturer
    has_voice = _has_audio_stream(merged_raw)
    voice_lufs = measure_loudness(merged_raw) if has_voice else None
    sfx_level = (voice_lufs if voice_lufs is not None else TARGET_LUFS) - SFX_BELOW_VOICE_LU
    sfx_items = []
    for ov in valid_overlays:
        if ov["sfx_idx"] is not None:
            sfx_lufs = measure_loudness(ov["sfx_path"])
            gain = 0.0 if sfx_lufs is None else _clamp_gain(sfx_level - sfx_lufs)
            sfx_items.append((ov["sfx_idx"], ov["sfx_path"], int(ov["time"] * 1000), gain))

    music_volume = "volume=0.2"
    if music_idx is not None:
        speech = _speech_intervals(mapped_words)
        if speech:
            active = "+".join(f"between(t,{start:.3f},{end:.3f})" for start, end in speech)
            music_volume = f"volume='if(gt({active},0),0.08,0.2)':eval=frame"

    if has_voice or sfx_items or music_idx is not None:
        # Mesure à blanc du mixage (audio seul) pour connaître le gain exact à appliquer
        measure_inputs = ["-i", str(merged_raw)] + [arg for item in sfx_items for arg in ("-i", str(item[1]))]
        measure_music = None
        if music_idx is not None:
            measure_inputs += music_input
            measure_music = f"[{len(sfx_items) + 1}:a]"
        measure_parts, measure_label = _audio_mix_filters(
            "[0:a]" if has_voice else None,
            [(f"[{k}:a]", delay, gain) for k, (_, _, delay, gain) in enumerate(sfx_items, 1)],
            measure_music, music_volume, expected_duration)
        mix_lufs = _loudness_from_graph(measure_inputs, measure_parts, measure_label)
        final_gain = 0.0 if mix_lufs is None else _clamp_gain(TARGET_LUFS - mix_lufs)
        if mix_lufs is not None:
            print(f"[Audio] Niveau mesuré {mix_lufs:.1f} LUFS, correction {final_gain:+.1f} dB (cible {TARGET_LUFS} LUFS)")

        mix_parts, mix_label = _audio_mix_filters(
            "[0:a]" if has_voice else None,
            [(f"[{idx}:a]", delay, gain) for idx, _, delay, gain in sfx_items],
            f"[{music_idx}:a]" if music_idx is not None else None, music_volume, expected_duration)
        filter_parts.extend(mix_parts)
        peak_limit = 10 ** ((TARGET_TRUE_PEAK - TRUE_PEAK_MARGIN_DB) / 20)
        # Limitation suréchantillonnée ×4 : approxime un limiteur true-peak (les crêtes inter-échantillons
        # réapparaissent sinon après l'encodage AAC)
        filter_parts.append(
            f"{mix_label}volume={final_gain:.2f}dB,aresample=192000,"
            f"alimiter=limit={peak_limit:.4f}:attack=5:release=50:level=0,aresample=48000[aout]"
        )
        audio_maps = ["-map", "[aout]"]
    else:
        audio_maps = []

    with tempfile.NamedTemporaryFile(suffix=".mp4", dir=output_path.parent, delete=False) as temp_file:
        temp_path = Path(temp_file.name)
    try:
        # v1.2.0 - CRF Profile Selection with intelligent preset
        profile = CRF_PROFILES.get(export_profile, CRF_PROFILES["balanced"])
        print(f"[Render] Export profile: {export_profile} - {profile['desc']}")

        cmd_final = [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            *audio_maps,
            "-c:v", "libx264",
            "-pix_fmt", "yuv420p",
            "-preset", profile["preset"],
            "-crf", str(profile["crf"]),
            "-c:a", "aac",
            "-b:a", profile["audio"],
            "-movflags", "+faststart",
            str(temp_path),
        ]
        run_ffmpeg(cmd_final)
        actual_duration = get_video_duration(temp_path)
        tolerance = min(expected_duration * 0.2, max(0.1, expected_duration * 0.02))
        if actual_duration + tolerance < expected_duration:
            raise RuntimeError(
                f"Rendu tronqué : durée obtenue {actual_duration:.2f} s, "
                f"durée attendue {expected_duration:.2f} s. Le clip n'a pas été exporté."
            )
        temp_path.replace(output_path)
    finally:
        temp_path.unlink(missing_ok=True)
    print(f"[OK] Clip exporté : {output_path.name}")


# ==========================================
# PIPELINE PRINCIPAL
# ==========================================
def process_vod(video_path: Path, chat_json_path: Path | None = None) -> None:
    chat_peaks = detect_chat_peaks(chat_json_path)
    words_data = transcribe_video(video_path)
    agent1_input = format_transcript_for_agent1(words_data, chat_peaks)

    video_duration = get_video_duration(video_path)
    clips = run_agent_1(agent1_input, video_duration=video_duration)
    print(f"[Agent 1] {len(clips)} clip(s) détecté(s).")
    found = len(clips)
    clips = ensure_minimum_clips(clips, words_data, chat_peaks, video_duration)
    if len(clips) > found:
        print(f"[Agent 1] {len(clips) - found} extrait(s) de secours ajouté(s) pour atteindre {len(clips)}.")

    # Détecte la caméra une seule fois pour toute la vidéo
    print("[Détection] Analyse de la vidéo pour détecter la caméra automatiquement...")
    detected_camera = detect_facecam(video_path)
    
    used_assets = {"memes": set(), "sfx": set(), "history": load_asset_usage()}
    assets = get_available_assets()
    
    for clip_idx, clip in enumerate(clips, 1):
        clip_id = clip.get("clip_id", "clip")
        print(f"\n--- Clip {clip_idx}/{len(clips)}: {clip_id} - {clip.get('hook_title', '')} ---")
        
        plan = run_agent_2(clip, words_data, assets, used_assets=used_assets)
        (WORK_DIR / f"{clip_id}_plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        safe_title = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in clip.get("hook_title", clip_id))
        out_file = OUTPUT_DIR / f"{clip_id}_{safe_title[:40]}.mp4"
        render_clip_with_ffmpeg(video_path, clip, plan, words_data, out_file, detected_camera=detected_camera)
        record_asset_usage(plan)


if __name__ == "__main__":
    mp4_files = list(INPUT_DIR.glob("*.mp4"))
    if not mp4_files:
        print(f"Place un fichier .mp4 dans le dossier : {INPUT_DIR}")
    else:
        video = mp4_files[0]
        matching_chat = INPUT_DIR / f"{video.stem}.json"
        if matching_chat.exists():
            chat_file = matching_chat
        else:
            other_jsons = list(INPUT_DIR.glob("*.json"))
            chat_file = other_jsons[0] if other_jsons else None

        process_vod(video, chat_file)
