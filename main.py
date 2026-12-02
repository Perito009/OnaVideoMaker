import json
import os
import re
import subprocess
import time
from collections import defaultdict
from pathlib import Path
import requests
from faster_whisper import WhisperModel
from openai import OpenAI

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

for d in [INPUT_DIR, WORK_DIR, OUTPUT_DIR, MEMES_DIR, SFX_DIR]:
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
            print("[FFmpeg] La version fournie ne démarre pas (bibliothèque manquante). "
                  f"Utilisation de la version installée : {alternative}")
            cmd[0] = alternative
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                  creationflags=_NO_WINDOW)
            if proc.returncode == 0:
                FFMPEG = alternative
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", errors="replace")[-1500:]
        if (proc.returncode & 0xFFFFFFFF) == 0xC0000135:
            tail = "Une bibliothèque nécessaire à FFmpeg est introuvable. Installez une version autonome de FFmpeg."
        raise RuntimeError(f"FFmpeg a échoué (code {proc.returncode}) :\n{tail}")

# Clés API (définies via variables d'environnement ou injectées par l'interface)
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY") or "placeholder")
GIPHY_API_KEY = os.getenv("GIPHY_API_KEY", "")
MODEL_NAME = "gpt-4o-mini"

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


def detect_facecam(video_path: Path, samples: int = 24, interval: int = 20) -> dict | None:
    """Repère la webcam (visage) dans un coin de la vidéo.

    Retourne {"cam_w", "cam_h", "cam_x", "cam_y"} sur une base 1920x1080, ou None si rien de fiable n'est trouvé.
    """
    import numpy as np

    width, height = 320, 180
    cmd = [FFMPEG, "-v", "error", "-i", str(video_path),
           "-vf", f"fps=1/{interval},scale={width}:{height}", "-frames:v", str(samples),
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and shutil.which("ffmpeg"):
        cmd[0] = shutil.which("ffmpeg")
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_NO_WINDOW)
    frame_size = width * height * 3
    count = len(proc.stdout) // frame_size
    if proc.returncode != 0 or count < 3:
        return None
    frames = np.frombuffer(proc.stdout[:count * frame_size], np.uint8).reshape(count, height, width, 3).astype(np.float32)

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
def transcribe_video(
    video_path: Path,
    model_size: str = "medium",
    device: str = "auto",
    cpu_threads: int | None = None,
) -> list[dict]:
    """Transcrit la vidéo en liste de mots avec leurs timestamps exacts (GPU si dispo, sinon CPU)."""
    cache_file = WORK_DIR / f"{video_path.stem}_{model_size}_words.json"
    if cache_file.exists():
        print(f"[Cache] Transcription chargée depuis {cache_file.name}")
        return json.loads(cache_file.read_text(encoding="utf-8"))

    print(f"[Whisper] Transcription de {video_path.name} en cours...")
    model = None
    if device in ("auto", "cuda"):
        try:
            model = WhisperModel(model_size, device="cuda", compute_type="float16")
        except Exception as exc:
            print(f"[Whisper] GPU indisponible ({exc}), bascule sur le CPU.")
    if model is None:
        model = WhisperModel(
            model_size,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads or (os.cpu_count() or 1),
        )
    segments, _ = model.transcribe(str(video_path), language="fr", word_timestamps=True)

    words_data = []
    for segment in segments:
        if not segment.words:
            continue
        for w in segment.words:
            words_data.append({
                "word": w.word.strip(),
                "start": round(w.start, 2),
                "end": round(w.end, 2),
            })

    cache_file.write_text(json.dumps(words_data, ensure_ascii=False, indent=2), encoding="utf-8")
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

Réponds UNIQUEMENT avec un objet JSON valide suivant exactement ce schéma :
{
  "clips": [
    {
      "clip_id": "clip_01",
      "start_time": 120.0,
      "end_time": 155.0,
      "hook_title": "Titre court et percutant (max 6 mots)",
      "viral_score": 8.5,
      "reason": "Explication courte du potentiel"
    }
  ]
}"""


def run_agent_1(prompt_payload_text: str, *, llm_client: OpenAI | None = None, model_name: str | None = None) -> list[dict]:
    print("[Agent 1] Sélection des meilleurs moments...")
    response = (llm_client if llm_client is not None else client).chat.completions.create(
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_1_SYSTEM_PROMPT},
            {"role": "user", "content": f"Voici les données du stream :\n\n{prompt_payload_text}"},
        ],
    )
    payload = json.loads(response.choices[0].message.content)
    clips = payload.get("clips", [])
    (WORK_DIR / "agent1_clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    return clips


# ==========================================
# ÉTAPE 3 : AGENT 2 (MONTEUR) + RECHERCHE WEB
# ==========================================
AGENT_2_SYSTEM_PROMPT = """Tu es un monteur vidéo dynamique spécialisé dans le gaming et le divertissement vertical (9:16).
À partir de la transcription mot à mot (en secondes relatives au début du clip, où 0.0 est le début du clip) et des fichiers locaux disponibles, génère la timeline de montage.

Règles strictes :
- Jump cuts : liste les intervalles à conserver dans "cuts_to_keep". Élimine les silences > 0.7s. Si aucun silence notable n'est présent, garde [{"start": 0.0, "end": durée_totale}].
- Zooms : ajoute des entrées dans "zoom_events" (max 1 zoom toutes les 6 secondes).
- Overlays (Mèmes & SFX) : Maximum 1 à 2 overlays par clip. Positions autorisées : "bottom_right", "top_right", "bottom_left".
  1. Cherche D'ABORD un fichier pertinent dans "available_memes". Si tu en trouves un, mets son nom exact dans "meme_file" et laisse "search_meme_query" vide ("").
  2. Si AUCUN fichier local ne correspond à la blague ou réaction, laisse "meme_file" vide ("") et indique 2 à 3 mots-clés simples en anglais dans "search_meme_query" (ex: "shocked cat", "crying jordan", "explosion") pour le télécharger automatiquement sur Internet.
  3. Pour le bruitage, utilise uniquement un fichier de "available_sfx" dans "sfx_file" (ou "").

Réponds UNIQUEMENT avec un JSON valide suivant ce schéma :
{
  "cuts_to_keep": [{"start": 0.0, "end": 15.0}],
  "zoom_events": [{"start": 2.0, "end": 4.0, "scale": 1.15, "target": "facecam"}],
  "overlays": [
    {
      "time": 5.0,
      "duration": 2.0,
      "meme_file": "",
      "search_meme_query": "confused travolta",
      "sfx_file": "vine_boom.mp3",
      "position": "bottom_right"
    }
  ]
}"""


def get_available_assets() -> dict[str, list[str]]:
    memes = [f.name for f in MEMES_DIR.iterdir() if f.is_file() and not f.name.startswith(".")]
    sfx = [f.name for f in SFX_DIR.iterdir() if f.is_file() and not f.name.startswith(".")]
    return {"available_memes": memes, "available_sfx": sfx}


def fetch_meme_from_web(query: str) -> str | None:
    """Télécharge un mème MP4 depuis Giphy et le sauvegarde dans assets/memes/."""
    clean_query = query.strip()
    if not clean_query or not GIPHY_API_KEY:
        return None

    safe_name = re.sub(r"[^a-z0-9_]+", "_", clean_query.lower()).strip("_")[:35]
    target_path = MEMES_DIR / f"web_{safe_name}.mp4"

    if target_path.exists():
        return target_path.name

    try:
        resp = requests.get(
            "https://api.giphy.com/v1/gifs/search",
            params={
                "api_key": GIPHY_API_KEY,
                "q": clean_query,
                "limit": 1,
                "rating": "pg-13",
            },
            timeout=8,
        )
        resp.raise_for_status()
        results = resp.json().get("data", [])
        if not results:
            return None

        mp4_url = results[0].get("images", {}).get("original", {}).get("mp4")
        if not mp4_url:
            return None

        print(f"[Téléchargement] Récupération du mème « {clean_query} » depuis Giphy…")
        with requests.get(mp4_url, timeout=30, stream=True) as download:
            download.raise_for_status()
            total = int(download.headers.get("content-length", 0))
            received = 0
            temp_path = target_path.with_suffix(".mp4.part")
            started = time.monotonic()
            try:
                with temp_path.open("wb") as file:
                    for chunk in download.iter_content(chunk_size=256 * 1024):
                        if not chunk:
                            continue
                        file.write(chunk)
                        received += len(chunk)
                        if total:
                            percent = int(received * 100 / total)
                            print(f"[Téléchargement] {percent}% — {received / 1_048_576:.1f}/{total / 1_048_576:.1f} Mo")
                        else:
                            elapsed = max(0.1, time.monotonic() - started)
                            print(f"[Téléchargement] {received / 1_048_576:.1f} Mo reçus — {received / elapsed / 1_048_576:.1f} Mo/s")
                temp_path.replace(target_path)
            except Exception:
                temp_path.unlink(missing_ok=True)
                raise
        print(f"[Web Meme] Téléchargé et ajouté à la bibliothèque : {target_path.name}")
        return target_path.name
    except Exception as exc:
        print(f"[Web Meme] Échec du téléchargement pour '{clean_query}' : {exc}")
        return None


def run_agent_2(clip_info: dict, words_data: list[dict], assets: dict, *,
                llm_client: OpenAI | None = None, model_name: str | None = None) -> dict:
    start_t = float(clip_info["start_time"])
    end_t = float(clip_info["end_time"])
    duration = round(end_t - start_t, 2)

    relative_words = [
        {
            "word": w["word"],
            "start": round(w["start"] - start_t, 2),
            "end": round(w["end"] - start_t, 2),
        }
        for w in words_data
        if w["end"] >= start_t and w["start"] <= end_t
    ]

    user_content = json.dumps(
        {
            "clip_duration_sec": duration,
            "hook_title": clip_info.get("hook_title", ""),
            "viral_score": clip_info.get("viral_score", 7.0),
            "words": relative_words,
            "assets": assets,
        },
        ensure_ascii=False,
    )

    response = (llm_client if llm_client is not None else client).chat.completions.create(
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_2_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    plan = json.loads(response.choices[0].message.content)
    plan.setdefault("cuts_to_keep", [{"start": 0.0, "end": duration}])
    plan.setdefault("zoom_events", [])
    plan.setdefault("overlays", [])
    return plan


# ==========================================
# ÉTAPE 4 : SOUS-TITRES & RENDU FFMPEG
# ==========================================
def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def build_ass_subtitles(words_data: list[dict], clip_start: float, clip_end: float, ass_path: Path) -> None:
    """Génère un fichier .ass simple et lisible pour format vertical 1080x1920."""
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,68,&H00FFFFFF,&H0000FFFF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,2,60,60,340,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    relevant = [
        {
            "word": w["word"],
            "start": max(0.0, w["start"] - clip_start),
            "end": min(clip_end - clip_start, w["end"] - clip_start),
        }
        for w in words_data
        if w["end"] >= clip_start and w["start"] <= clip_end
    ]

    events = []
    for i in range(0, len(relevant), 3):
        group = relevant[i : i + 3]
        if not group:
            continue
        s_t = format_ass_time(group[0]["start"])
        e_t = format_ass_time(max(group[-1]["end"], group[0]["start"] + 0.35))
        text = " ".join(g["word"] for g in group).replace("\n", " ")
        events.append(f"Dialogue: 0,{s_t},{e_t},Default,,0,0,0,,{text}")

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def get_overlay_coords(position: str, meme_w: int = 320, meme_h: int = 240) -> tuple[str, str]:
    """Retourne les expressions FFmpeg (x, y) sur une toile 1080x1920."""
    positions = {
        "bottom_right": ("W-w-40", "H-h-140"),
        "top_right": ("W-w-40", "640"),
        "bottom_left": ("40", "H-h-140"),
    }
    return positions.get(position, positions["bottom_right"])


def render_clip_with_ffmpeg(
    source_video: Path,
    clip_info: dict,
    plan: dict,
    words_data: list[dict],
    output_path: Path,
) -> None:
    """Découpe les segments, télécharge les mèmes web si besoin, applique zooms/effets et exporte en 9:16."""
    clip_id = clip_info["clip_id"]
    base_start = float(clip_info["start_time"])
    clip_work_dir = WORK_DIR / clip_id
    clip_work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Découper chaque segment de jump-cut et le concaténer
    part_files = []
    for idx, seg in enumerate(plan["cuts_to_keep"]):
        seg_start = base_start + float(seg["start"])
        seg_dur = max(0.2, float(seg["end"]) - float(seg["start"]))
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

    concat_list_file = clip_work_dir / "concat.txt"
    concat_list_file.write_text(
        "\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n",
        encoding="utf-8",
    )

    merged_raw = clip_work_dir / "merged_raw.mp4"
    run_ffmpeg([
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list_file),
        "-c", "copy",
        str(merged_raw),
    ])

    # 2. Générer le fichier de sous-titres .ass
    ass_path = clip_work_dir / "subs.ass"
    build_ass_subtitles(words_data, base_start, float(clip_info["end_time"]), ass_path)
    ass_escaped = ass_path.as_posix().replace(":", "\\:")

    # 3. Préparer les entrées FFmpeg (vidéo source + mèmes locaux ou web + SFX)
    inputs = ["-i", str(merged_raw)]
    input_idx = 1

    valid_overlays = []
    for ov in plan.get("overlays", []):
        meme_name = ov.get("meme_file", "").strip()
        search_query = ov.get("search_meme_query", "").strip()
        if not meme_name and search_query:
            downloaded_name = fetch_meme_from_web(search_query)
            if downloaded_name:
                meme_name = downloaded_name
                ov["meme_file"] = downloaded_name

        sfx_name = ov.get("sfx_file", "").strip()
        meme_path = MEMES_DIR / meme_name if meme_name else None
        sfx_path = SFX_DIR / sfx_name if sfx_name else None

        meme_idx = None
        if meme_path and meme_path.exists() and meme_path.is_file():
            inputs.extend(["-i", str(meme_path)])
            meme_idx = input_idx
            input_idx += 1

        sfx_idx = None
        if sfx_path and sfx_path.exists() and sfx_path.is_file():
            inputs.extend(["-i", str(sfx_path)])
            sfx_idx = input_idx
            input_idx += 1

        if meme_idx is not None or sfx_idx is not None:
            valid_overlays.append({
                "time": max(0.0, float(ov.get("time", 0.0))),
                "duration": max(0.3, float(ov.get("duration", 2.0))),
                "position": ov.get("position", "bottom_right"),
                "meme_idx": meme_idx,
                "sfx_idx": sfx_idx,
            })

    # 4. Construire le graphe de filtres vidéo (Cadrage 9:16 + Zooms + Mèmes + Sous-titres)
    cam_zoom_expr = "1.0"
    game_zoom_expr = "1.0"
    for z in plan.get("zoom_events", []):
        z_start = float(z.get("start", 0.0))
        z_end = float(z.get("end", 0.0))
        scale = min(1.35, max(1.0, float(z.get("scale", 1.12))))
        target = z.get("target", "facecam")
        if target == "gameplay":
            game_zoom_expr = f"if(between(t,{z_start:.2f},{z_end:.2f}),{scale:.2f},{game_zoom_expr})"
        else:
            cam_zoom_expr = f"if(between(t,{z_start:.2f},{z_end:.2f}),{scale:.2f},{cam_zoom_expr})"

    cam_zoom = (f",scale=w='trunc(iw*({cam_zoom_expr})/2)*2':h='trunc(ih*({cam_zoom_expr})/2)*2':eval=frame,"
                "crop=1080:624:(iw-ow)/2:(ih-oh)/2") if cam_zoom_expr != "1.0" else ""
    game_zoom = (f",scale=w='trunc(iw*({game_zoom_expr})/2)*2':h='trunc(ih*({game_zoom_expr})/2)*2':eval=frame,"
                 "crop=1080:1296:(iw-ow)/2:(ih-oh)/2") if game_zoom_expr != "1.0" else ""
    filter_parts = [
        f"[0:v]crop={_clamped_crop(FACECAM_CROP)},"
        f"scale=1080:624:force_original_aspect_ratio=increase,crop=1080:624{cam_zoom}[cam]",
        f"[0:v]crop={_clamped_crop(GAMEPLAY_CROP)},"
        f"scale=1080:1296:force_original_aspect_ratio=increase,crop=1080:1296{game_zoom}[game]",
        f"[cam][game]vstack=inputs=2[base_v]",
    ]

    current_v = "base_v"
    meme_w, meme_h = 640, 480
    for idx, ov in enumerate(valid_overlays):
        if ov["meme_idx"] is not None:
            x_expr, y_expr = get_overlay_coords(ov["position"], meme_w, meme_h)
            start_t = ov["time"]
            end_t = start_t + ov["duration"]
            m_scaled = f"m_scaled_{idx}"
            next_v = f"v_ov_{idx}"
            # Le mème démarre à son instant d'affichage (sinon il est déjà terminé quand on en a besoin).
            filter_parts.append(
                f"[{ov['meme_idx']}:v]scale={meme_w}:{meme_h}:force_original_aspect_ratio=decrease,"
                f"setsar=1,format=yuv420p,setpts=PTS-STARTPTS+{start_t:.2f}/TB[{m_scaled}];"
                f"[{current_v}][{m_scaled}]overlay=x={x_expr}:y={y_expr}:enable='between(t,{start_t:.2f},{end_t:.2f})':eof_action=pass[{next_v}]"
            )
            current_v = next_v

    filter_parts.append(f"[{current_v}]subtitles='{ass_escaped}'[vout]")

    # 5. Construire le mixage audio (Voix originale + SFX décalés)
    audio_maps = []
    sfx_streams = ["[0:a]"]
    for idx, ov in enumerate(valid_overlays):
        if ov["sfx_idx"] is not None:
            delay_ms = int(ov["time"] * 1000)
            s_delayed = f"sfx_d_{idx}"
            filter_parts.append(
                f"[{ov['sfx_idx']}:a]volume=0.8,adelay={delay_ms}|{delay_ms}[{s_delayed}]"
            )
            sfx_streams.append(f"[{s_delayed}]")

    if len(sfx_streams) > 1:
        filter_parts.append(
            f"{''.join(sfx_streams)}amix=inputs={len(sfx_streams)}:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        audio_maps = ["-map", "[aout]"]
    else:
        audio_maps = ["-map", "0:a?"]

    cmd_final = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        *audio_maps,
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    run_ffmpeg(cmd_final)
    print(f"[OK] Clip exporté : {output_path.name}")


# ==========================================
# PIPELINE PRINCIPAL
# ==========================================
def process_vod(video_path: Path, chat_json_path: Path | None = None) -> None:
    chat_peaks = detect_chat_peaks(chat_json_path)
    words_data = transcribe_video(video_path)
    agent1_input = format_transcript_for_agent1(words_data, chat_peaks)

    clips = run_agent_1(agent1_input)
    print(f"[Agent 1] {len(clips)} clip(s) détecté(s).")

    for clip in clips:
        clip_id = clip.get("clip_id", "clip")
        print(f"\n--- Traitement de {clip_id} : {clip.get('hook_title', '')} ---")
        assets = get_available_assets()
        plan = run_agent_2(clip, words_data, assets)
        (WORK_DIR / f"{clip_id}_plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        safe_title = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in clip.get("hook_title", clip_id))
        out_file = OUTPUT_DIR / f"{clip_id}_{safe_title[:40]}.mp4"
        render_clip_with_ffmpeg(video_path, clip, plan, words_data, out_file)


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
