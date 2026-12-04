import json
import math
import os
import re
import subprocess
import tempfile
import time
from collections import defaultdict
from pathlib import Path
import av
import requests
from faster_whisper import WhisperModel
from openai import OpenAI

# ==========================================
# CONFIGURATION GNRALE
# ==========================================
import shutil
import sys

FROZEN = getattr(sys, "frozen", False)
# Ressources embarques (assets par dfaut, ffmpeg) vs dossier de donnes utilisateur modifiable
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
BASE_DIR = (Path.home() / "Documents" / "OnaVideoMaker") if FROZEN else Path(__file__).parent
INPUT_DIR = BASE_DIR / "input"
WORK_DIR = BASE_DIR / "work"
OUTPUT_DIR = BASE_DIR / "output"
MEMES_DIR = BASE_DIR / "assets" / "memes"
SFX_DIR = BASE_DIR / "assets" / "sfx"

for d in [INPUT_DIR, WORK_DIR, OUTPUT_DIR, MEMES_DIR, SFX_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Premier lancement de la version installe : copie les assets fournis avec l'application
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
# vite l'ouverture d'une fentre console  chaque appel FFmpeg dans l'application fentre
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def run_ffmpeg(cmd: list[str]) -> None:
    """Excute FFmpeg et remonte la fin du log d'erreur en cas d'chec."""
    global FFMPEG
    cmd = [FFMPEG if c == "ffmpeg" else c for c in cmd[:1]] + cmd[1:]
    proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          creationflags=_NO_WINDOW)
    if (proc.returncode & 0xFFFFFFFF) == 0xC0000135 and Path(cmd[0]) == _bundled_ffmpeg:
        alternative = shutil.which("ffmpeg")
        if alternative and os.path.normcase(os.path.realpath(alternative)) != os.path.normcase(os.path.realpath(cmd[0])):
            print("[FFmpeg] WARN  La version fournie ne dmarre pas (DLL manquante).")
            print(f"[FFmpeg]  Utilisation de la version systme : {alternative}")
            cmd[0] = alternative
            proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                  creationflags=_NO_WINDOW)
            if proc.returncode == 0:
                FFMPEG = alternative
                print("[FFmpeg] OK Fallback russi")
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", errors="replace")[-1500:]
        if (proc.returncode & 0xFFFFFFFF) == 0xC0000135:
            raise RuntimeError(
                "[FFmpeg] ERREUR: Une bibliothque systme est manquante.\n"
                "Solutions:\n"
                "1. Tlchargez FFmpeg standalone: https://ffmpeg.org/download.html\n"
                "2. Extrayez dans: bin/ffmpeg.exe\n"
                "3. Redmarrez l'application"
            )
        raise RuntimeError(f"[FFmpeg] ERREUR (code {proc.returncode}):\n{tail}")

# Cls API (dfinies via variables d'environnement ou injectes par l'interface)
# NOTE: Validation de OPENAI_API_KEY dplace vers Worker.run() (aprs GUI disponible)
_openai_key = os.getenv("OPENAI_API_KEY", "").strip()
if _openai_key:
    client = OpenAI(api_key=_openai_key)
else:
    # Placeholder pour permettre au GUI de dmarrer
    # La vraie validation se fera dans Worker.run() quand l'utilisateur lance le traitement
    client = None

GIPHY_API_KEY = os.getenv("GIPHY_API_KEY", "")
MODEL_NAME = "gpt-4o-mini"

# Profils d'export intelligents (v1.1.0 - Optimisation CRF)
export_profile = os.getenv("EXPORT_PROFILE", "balanced")  # maximum, balanced, fast
CRF_PROFILES = {
    "maximum": {"crf": 16, "preset": "slow", "audio": "256k", "desc": "Archivage/YouTube (max qualit)"},
    "balanced": {"crf": 20, "preset": "medium", "audio": "192k", "desc": "TikTok optimal (dfaut)"},
    "fast": {"crf": 24, "preset": "faster", "audio": "128k", "desc": "Web/Mobile (compression max)"},
}

# Coordonnes de recadrage sur ta source 1920x1080 : "largeur:hauteur:x:y"
FACECAM_CROP = "iw*0.17188:ih*0.25926:iw*0.6875:ih*0.74074"
GAMEPLAY_CROP = "iw:ih:0:0"


def _clamped_crop(spec: str) -> str:
    """Borne un recadrage w:h:x:y aux dimensions relles de la vido source."""
    try:
        w, h, x, y = (float(v) for v in spec.split(":"))
    except ValueError:
        return spec  # expressions relatives (iw, ih) dj indpendantes de la rsolution
    return (f"w='min({w:g},iw)':h='min({h:g},ih)':"
            f"x='min({x:g},iw-ow)':y='min({y:g},ih-oh)'")


def get_video_duration(video_path: Path) -> float:
    """Retourne la dure du flux vido en secondes."""
    with av.open(str(video_path)) as container:
        if not container.streams.video:
            raise ValueError(f"Aucun flux vido dans {video_path.name}.")
        stream = container.streams.video[0]
        if stream.duration is not None and stream.time_base is not None:
            duration = float(stream.duration * stream.time_base)
        elif container.duration is not None:
            duration = container.duration / av.time_base
        else:
            raise ValueError(f"Dure vido indisponible pour {video_path.name}.")
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Dure vido invalide pour {video_path.name}.")
    return duration


def _validate_time_range(item: dict, start_key: str, end_key: str, duration: float, description: str) -> tuple[float, float]:
    try:
        start, end = float(item[start_key]), float(item[end_key])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"{description} : horaires invalides pour une dure de {duration:.3f} s.") from exc
    if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end <= duration):
        raise ValueError(
            f"{description} : intervalle {start}{end} s hors de la dure autorise de {duration:.3f} s. "
            "Relance le traitement pour obtenir une rponse IA valide."
        )
    return start, end


def validate_clip_times(clip: dict, video_duration: float) -> None:
    _validate_time_range(clip, "start_time", "end_time", video_duration, "Slection du clip")


def validate_cut_times(cuts: list[dict] | None, clip_duration: float) -> float:
    if not isinstance(cuts, list) or not cuts:
        raise ValueError("Plan de dcoupe invalide : aucun segment  conserver.")
    total = 0.0
    for cut in cuts:
        start, end = _validate_time_range(cut, "start", "end", clip_duration, "Plan de dcoupe")
        total += end - start
    return total


def _map_interval_to_cuts(start: float, end: float, cuts: list[dict]) -> list[tuple[float, float]]:
    """Map an interval in the original clip onto the concatenated timeline."""
    mapped = []
    offset = 0.0
    for cut in cuts:
        cut_start, cut_end = float(cut["start"]), float(cut["end"])
        overlap_start, overlap_end = max(start, cut_start), min(end, cut_end)
        if overlap_start < overlap_end:
            mapped.append((offset + overlap_start - cut_start, offset + overlap_end - cut_start))
        offset += cut_end - cut_start
    return mapped


def detect_facecam(video_path: Path, samples: int = 24, interval: int = 20) -> dict | None:
    """Repre la webcam (visage) dans un coin de la vido.

    Retourne {"cam_w", "cam_h", "cam_x", "cam_y"} sur une base 1920x1080, ou None si rien de fiable n'est trouv.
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

    # Peau en YCbCr, observe de faon persistante : un visage reste au mme endroit, pas le dcor du jeu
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

# Mots / emotes cls indiquant une raction forte dans le chat
HYPE_KEYWORDS = {
    "clip", "ptdr", "mdr", "lol", "lmao", "kekw", "lul", "omegalul",
    "no way", "insane", "incroyable", "dinguerie", "w", "gg", "rip", "f"
}


# ==========================================
# TAPE 1A : ANALYSE DES PICS DU CHAT TWITCH
# ==========================================
def _extract_chat_timestamp_sec(msg: dict) -> float | None:
    """Extrait le timestamp en secondes depuis diffrents formats de JSON chat Twitch."""
    if isinstance(msg.get("content_offset_seconds"), (int, float)):
        return float(msg["content_offset_seconds"])
    if isinstance(msg.get("offset"), (int, float)):
        return float(msg["offset"])
    if isinstance(msg.get("time"), (int, float)):
        return float(msg["time"])
    return None


def _extract_chat_text(msg: dict) -> str:
    """Extrait le texte du message quel que soit le schma du JSON."""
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
    """Dtecte les fentres o l'activit et/ou les mots-cls du chat explosent."""
    if not chat_json_path or not chat_json_path.exists():
        print("[Chat] Aucun fichier JSON de chat trouv, poursuite avec transcription seule.")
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
        print("[Chat] Aucun message horodat exploitable dans le JSON.")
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
    print(f"[Chat] {len(top_peaks)} pic(s) de chat dtect(s) (moyenne : {avg_count:.1f} msg/{bucket_sec}s).")
    return top_peaks


# ==========================================
# TAPE 1B : TRANSCRIPTION MOT  MOT
# ==========================================
def transcribe_video(
    video_path: Path,
    model_size: str = "medium",
    device: str = "auto",
    cpu_threads: int | None = None,
) -> list[dict]:
    """Transcrit la vido en liste de mots avec leurs timestamps exacts (GPU si dispo, sinon CPU)."""
    cache_file = WORK_DIR / f"{video_path.stem}_{model_size}_words.json"
    if cache_file.exists():
        print(f"[Cache] Transcription charge depuis {cache_file.name}")
        return json.loads(cache_file.read_text(encoding="utf-8"))

    print(f"[Whisper] Transcription de {video_path.name} en cours...")
    print(f"[Whisper] Modle: {model_size} | Device: {device}")
    print(f"[Whisper] [TIME]  ATTENTION: Cette tape peut prendre 5-30 minutes selon votre matriel")

    model = None
    device_actual = device
    if device in ("auto", "cuda"):
        try:
            print(f"[Whisper] Tentative: GPU CUDA...")
            model = WhisperModel(model_size, device="cuda", compute_type="float16")
            device_actual = "cuda"
            print(f"[Whisper] OK GPU CUDA dtect et activ")
        except Exception as exc:
            print(f"[Whisper] ERR GPU indisponible ({exc})")
            device_actual = "cpu"

    if model is None:
        print(f"[Whisper] Utilisation du CPU ({cpu_threads or os.cpu_count()} curs)...")

        # Stratgie de fallback: essayer small puis tiny si choue
        models_to_try = [model_size]
        if model_size != "small":
            models_to_try.append("small")
        if model_size != "tiny":
            models_to_try.append("tiny")

        last_error = None
        for attempt_model in models_to_try:
            try:
                print(f"[Whisper] Tentative chargement: {attempt_model}...")
                model = WhisperModel(
                    attempt_model,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=cpu_threads or (os.cpu_count() or 1),
                )
                if attempt_model != model_size:
                    print(f"[Whisper] ! Modle {model_size} indisponible, utilisation de {attempt_model}")
                print(f"[Whisper] OK {attempt_model} charg avec succs")
                break
            except Exception as exc:
                last_error = exc
                print(f"[Whisper] ERR Erreur {attempt_model}: {str(exc)[:100]}")

                # Nettoyer le cache du modle problmatique
                if attempt_model == models_to_try[0]:  # Seulement pour le premier essai
                    print(f"[Whisper] Nettoyage du cache pour {attempt_model}...")
                    try:
                        hf_cache = os.getenv("HF_HOME")
                        if not hf_cache:
                            hf_cache = os.getenv("HF_HUB_CACHE")
                        if not hf_cache:
                            hf_cache = str(Path.home() / ".cache" / "huggingface")

                        cache_path = Path(hf_cache) if hf_cache.endswith("hub") else Path(hf_cache) / "hub"

                        # Nettoyer avec rglob pour tre sr
                        if cache_path.exists():
                            for d in cache_path.rglob(f"*faster-whisper-{attempt_model}*"):
                                if d.is_dir():
                                    shutil.rmtree(d, ignore_errors=True)
                                    print(f"[Whisper] - Supprim: {d.name}")

                            # Supprimer aussi les fichiers incomplets
                            for f in cache_path.rglob("*incomplete*"):
                                try:
                                    if f.is_file():
                                        f.unlink()
                                except:
                                    pass

                        # Attendre la libration des ressources
                        time.sleep(2)
                        print(f"[Whisper] Tentative re-tlchargement {attempt_model}...")

                        # Retenter avec le mme modle
                        model = WhisperModel(
                            attempt_model,
                            device="cpu",
                            compute_type="int8",
                            cpu_threads=cpu_threads or (os.cpu_count() or 1),
                        )
                        print(f"[Whisper] OK {attempt_model} tlcharg et charg avec succs")
                        break
                    except Exception as e:
                        print(f"[Whisper] ! Nettoyage chou: {e}")
                        # Continuer avec le prochain modle

        if model is None:
            raise RuntimeError(
                f"[Whisper] Impossible de charger un modle Whisper:\n"
                f"  Dernire erreur: {last_error}\n"
                f"\n"
                f"  SOLUTIONS RECOMMANDES:\n"
                f"  1. Vrifiez votre connexion Internet (minimum 100 Mbps)\n"
                f"  2. Fermez l'application, attendez 30 secondes\n"
                f"  3. Ouvrez  nouveau l'application\n"
                f"  4. Nettoyez le cache manuellement en PowerShell:\n"
                f"     Remove-Item -Path \"$env:USERPROFILE\\.cache\\huggingface\\hub\\models--*\" -Recurse -Force\n"
                f"  5. Redmarrez l'ordinateur\n"
                f"  6. Rinstallez l'application depuis dist\\OnaVideoMaker-Windows.zip"
            )

    print(f"[Whisper]  Transcription en cours... (ne ferme pas l'application)")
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
    print(f"[Whisper] OK Transcription complte: {len(words_data)} mots horodats")
    return words_data


def format_transcript_for_agent1(words_data: list[dict], chat_peaks: list[dict]) -> str:
    """Combine transcription horodate (~10s) et pics d'activit du chat."""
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

    peak_lines = ["=== PICS D'ACTIVIT DU CHAT TWITCH ==="]
    for p in chat_peaks:
        samples = " | ".join(p.get("sample_messages", []))
        peak_lines.append(
            f"- [{p['start_sec']:.1f}s - {p['end_sec']:.1f}s] "
            f"{p['msg_count']} msgs, {p['hype_hits']} mots/emotes hype (score {p['hype_score']}) "
            f"| Exemples : {samples}"
        )

    return f"{transcript_block}\n\n" + "\n".join(peak_lines)


# ==========================================
# TAPE 2 : AGENT 1 (DTECTIVE)
# ==========================================
AGENT_1_SYSTEM_PROMPT = """Tu es un diteur spcialis dans les formats courts viraux (TikTok, YouTube Shorts, Reels) pour des streamers Twitch.
Analyse la transcription horodate ainsi que les pics d'activit du chat fournis. Identifie les meilleurs extraits autonomes (entre 20 et 55 secondes) ayant un fort potentiel de rtention.

Critres de slection :
1. Un "hook" (accroche ou action/raction immdiate) ds les 3 premires secondes.
2. Une progression claire menant  une chute, un fail, un clutch ou une raction forte (souvent corrle  un pic de chat, mais pas uniquement).
3. Comprhensible sans avoir suivi le reste du live.
4. Propose toujours au moins un extrait : si aucun moment n'est vraiment viral, choisis le meilleur moment disponible et donne-lui un viral_score faible et honnte. Ne renvoie jamais une liste "clips" vide si la vido contient du contenu exploitable.

Le viral_score est une note de 0  10. Une note infrieure  7 signifie que le potentiel viral est faible, mais l'extrait doit quand mme tre propos pour montage.

Rponds UNIQUEMENT avec un objet JSON valide suivant exactement ce schma :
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
# FACECAM_CROP est REMPLAC par dtection automatique dans render_clip_with_ffmpeg


def run_agent_1(prompt_payload_text: str, *, llm_client: OpenAI | None = None, model_name: str | None = None,
                video_duration: float | None = None) -> list[dict]:
    print("[Agent 1] Slection des meilleurs moments...")
    duration_info = (
        f"Dure de la vido : {video_duration:.6f} secondes. "
        "Chaque clip doit commencer  0 seconde ou aprs et se terminer avant ou  la fin de la vido.\n\n"
        if video_duration is not None else ""
    )
    response = (llm_client if llm_client is not None else client).chat.completions.create(
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.3,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_1_SYSTEM_PROMPT},
            {"role": "user", "content": f"{duration_info}Voici les donnes du stream :\n\n{prompt_payload_text}"},
        ],
    )
    payload = json.loads(response.choices[0].message.content)
    clips = payload.get("clips", [])
    if video_duration is not None:
        for clip in clips:
            validate_clip_times(clip, video_duration)
    (WORK_DIR / "agent1_clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    return clips


# ==========================================
# TAPE 3 : AGENT 2 (MONTEUR) + RECHERCHE WEB
# ==========================================
AGENT_2_SYSTEM_PROMPT = """Tu es un monteur vido dynamique spcialis dans le gaming et le divertissement vertical (9:16).
 partir de la transcription mot  mot (en secondes relatives au dbut du clip, o 0.0 est le dbut du clip) et des fichiers locaux disponibles, gnre la timeline de montage.

Rgles strictes :
- Jump cuts : liste les intervalles  conserver dans "cuts_to_keep". limine les silences > 0.7s. Si aucun silence notable n'est prsent, garde [{"start": 0.0, "end": dure_totale}].
- Zooms : ajoute des entres dans "zoom_events" (max 1 zoom toutes les 6 secondes).
- Crossfades : indique les coupures a adoucir dans "crossfades" (duree: 0.2-0.5s). Elles produisent des fondus au noir et audio sans raccourcir la timeline.
- Overlays (Mmes & SFX) : Maximum 1  2 overlays par clip. DIVERSIFICATION OBLIGATOIRE : Ne rutilise PAS le mme mme ou SFX pour plusieurs clips - utilise des fichiers diffrents.
  1. Cherche D'ABORD un fichier pertinent dans "available_memes". Si tu en trouves un, mets son nom exact dans "meme_file" et laisse "search_meme_query" vide ("").
  2. Si AUCUN fichier local ne correspond  la blague ou raction, laisse "meme_file" vide ("") et indique 2  3 mots-cls simples en anglais dans "search_meme_query" (ex: "shocked cat", "crying jordan", "explosion") pour le tlcharger automatiquement sur Internet.
  3. Pour le bruitage, utilise uniquement un fichier de "available_sfx" dans "sfx_file" (ou ""). ALTERNE entre les diffrents SFX disponibles.
  4. Les positions autorises sont : "bottom_right", "top_right", "bottom_left" - VARIE les positions aussi.

Rponds UNIQUEMENT avec un JSON valide suivant ce schma :
{
  "cuts_to_keep": [{"start": 0.0, "end": 15.0}],
  "zoom_events": [{"start": 2.0, "end": 4.0, "scale": 1.15, "target": "facecam"}],
  "crossfades": [{"at_cut": 0, "duration": 0.3}],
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


def extract_meme_frame(meme_path: Path, time_offset: float = 0.5) -> Path | None:
    """Extrait une frame d'une vido mme MP4  PNG pour overlay.

    v1.1.1 Fix: Handle MP4 memes properly by extracting frames instead of using as direct input
    """
    if not meme_path.exists() or not meme_path.suffix.lower() in (".mp4", ".webm", ".mov"):
        return meme_path if meme_path.suffix.lower() in (".png", ".jpg") else None

    # Extraire frame au time_offset (par dfaut middle du clip)
    frame_path = WORK_DIR / f"meme_frame_{meme_path.stem}_{int(time_offset*100)}.png"

    if frame_path.exists():
        return frame_path  # Cache hit

    try:
        cmd = [
            FFMPEG, "-y",
            "-i", str(meme_path),
            "-vf", f"select=eq(t\\,{time_offset}),scale=iw:ih:force_original_aspect_ratio=decrease,format=rgba",
            "-frames:v", "1",
            str(frame_path),
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=_NO_WINDOW, timeout=5)

        if proc.returncode == 0 and frame_path.exists() and frame_path.stat().st_size > 100:
            print(f"[Meme] OK Frame extrait: {meme_path.name}  {frame_path.name}")
            return frame_path
        else:
            print(f"[Meme] WARN Extraction echoutee: {meme_path.name}")
            return None
    except Exception as e:
        print(f"[Meme] ERR Erreur extraction: {e}")
        return None


def is_frame_black(frame_path: Path, threshold: int = 50) -> bool:
    """Vrifie si une frame est trop sombre (indicateur d'erreur d'extraction)."""
    try:
        import numpy as np
        with av.open(str(frame_path)) as container:
            if container.streams.video:
                frame = container.streams.video[0].codec_context.decode(
                    next(iter(container.demux(container.streams.video[0])))
                )
                # Moyenne des pixels RGB
                frame_array = frame.to_ndarray(format="rgb24")
                avg_brightness = frame_array.mean()
                return avg_brightness < threshold
    except:
        pass
    return False


def fetch_meme_from_web(query: str) -> str | None:
    """Tlcharge un mme MP4 depuis Giphy et le sauvegarde dans assets/memes/."""
    clean_query = query.strip()
    if not clean_query or not GIPHY_API_KEY:
        return None

    safe_name = re.sub(r"[^a-z0-9_]+", "_", clean_query.lower()).strip("_")[:35]
    target_path = MEMES_DIR / f"web_{safe_name}.mp4"

    if target_path.exists():
        return target_path.name

    max_retries = 3
    for attempt in range(max_retries):
        try:
            resp = requests.get(
                "https://api.giphy.com/v1/gifs/search",
                params={
                    "api_key": GIPHY_API_KEY,
                    "q": clean_query,
                    "limit": 1,
                    "rating": "pg-13",
                },
                timeout=(3, 10),
            )
            resp.raise_for_status()
            data = resp.json()
            if not data.get("data"):
                print(f"[Giphy] WARN  Mme non trouv: '{clean_query}'")
                return None

            gif_data = data["data"][0]
            download_url = gif_data.get("mp4_url") or gif_data.get("url")
            if not download_url:
                print(f"[Giphy] WARN  Format mme incompatible: '{clean_query}'")
                return None

            resp_vid = requests.get(download_url, timeout=15)
            resp_vid.raise_for_status()
            target_path.write_bytes(resp_vid.content)
            size_mb = target_path.stat().st_size / (1024 * 1024)
            print(f"[Giphy] OK Mme tlcharg: {safe_name}.mp4 ({size_mb:.2f} MB)")
            return target_path.name
        except (requests.RequestException, ValueError) as exc:
            if attempt < max_retries - 1:
                print(f"[Giphy]  Retry {attempt + 1}/{max_retries}... ({exc})")
                time.sleep(2 ** attempt)  # Exponential backoff
            else:
                print(f"[Giphy] ERR chec aprs {max_retries} tentatives: {exc}")
                return None
    return None


# ==========================================
# TAPE 4 : SOUS-TITRES & RENDU FFMPEG
# ==========================================

def run_agent_2(clip_info: dict, words_data: list[dict], assets: dict, used_assets: dict | None = None,
                llm_client: OpenAI | None = None, model_name: str | None = None) -> dict:
    import random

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

    # Filtre les assets dej utilises pour forcer la diversification
    available_assets = dict(assets)
    if used_assets:
        available_assets["available_memes"] = [m for m in assets.get("available_memes", [])
                                              if m not in used_assets.get("memes", [])]
        available_assets["available_sfx"] = [s for s in assets.get("available_sfx", [])
                                            if s not in used_assets.get("sfx", [])]

        # Si aucun asset inutilise n'est disponible, utiliser tous (cycle)
        if not available_assets["available_memes"]:
            available_assets["available_memes"] = assets.get("available_memes", [])
        if not available_assets["available_sfx"]:
            available_assets["available_sfx"] = assets.get("available_sfx", [])

        if available_assets["available_memes"]:
            print(f"[Diversification] Memes disponibles: {available_assets['available_memes']}")
        if available_assets["available_sfx"]:
            print(f"[Diversification] SFX disponibles: {available_assets['available_sfx']}")

    # Generer le plan avec une graine aleatoire pour plus de variete
    random.seed()  # Reinitialiser seed

    user_content = json.dumps(
        {
            "clip_duration_sec": duration,
            "hook_title": clip_info.get("hook_title", ""),
            "viral_score": clip_info.get("viral_score", 7.0),
            "words": relative_words,
            "assets": available_assets,
            "IMPORTANT": "PRIORITE: Choisir des MEMES et SFX DIFFERENTS de ceux deja utilises. Chaque clip doit avoir ses propres assets pour plus de variete et d'interet.",
        },
        ensure_ascii=False,
    )

    response = (llm_client if llm_client is not None else client).chat.completions.create(
        model=model_name if model_name is not None else MODEL_NAME,
        temperature=0.7,  # Augmente temperature pour plus de variete
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": AGENT_2_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
    )
    plan = json.loads(response.choices[0].message.content)
    plan.setdefault("cuts_to_keep", [{"start": 0.0, "end": duration}])
    plan.setdefault("zoom_events", [])
    plan.setdefault("crossfades", [])
    plan.setdefault("overlays", [])

    # POST-PROCESSING: Forcer la diversite si l'IA a reuse les memes
    for overlay in plan.get("overlays", []):
        meme = overlay.get("meme_file", "").strip()
        sfx = overlay.get("sfx_file", "").strip()

        # Si meme a deja ete utilise, choisir un autre
        if meme and used_assets and meme in used_assets.get("memes", set()):
            alternatives = available_assets.get("available_memes", assets.get("available_memes", []))
            if alternatives:
                chosen = random.choice(alternatives)
                print(f"[Diversification] Remplacement {meme} -> {chosen}")
                overlay["meme_file"] = chosen
                overlay["search_meme_query"] = ""

        # Si SFX a deja ete utilise, choisir un autre
        if sfx and used_assets and sfx in used_assets.get("sfx", set()):
            alternatives = available_assets.get("available_sfx", assets.get("available_sfx", []))
            if alternatives:
                chosen = random.choice(alternatives)
                print(f"[Diversification] Remplacement SFX {sfx} -> {chosen}")
                overlay["sfx_file"] = chosen

    return plan


# ==========================================
# TAPE 4 : SOUS-TITRES & RENDU FFMPEG
# ==========================================
def format_ass_time(seconds: float) -> str:
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"


def build_ass_subtitles(words_data: list[dict], clip_start: float, clip_end: float, ass_path: Path) -> None:
    """Gnre un fichier .ass optimis pour format vertical TikTok (1080x1920) - v1.1.0"""
    header = """[Script Info]
Title: OnaVideoMaker Clip
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,68,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,200,1
Style: Accent,Arial,68,&H0000FFFF,&H000000FF,&H00000000,&H00000000,-1,0,0,0,100,100,0,0,1,4,2,2,80,80,200,1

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
        if w["end"] > clip_start and w["start"] < clip_end
    ]

    events = []
    # Grouper intelligemment: 2-4 mots par ligne avec alternance de styles
    i = 0
    event_count = 0
    while i < len(relevant):
        # Grouper entre 2-4 mots
        group_size = min(3, len(relevant) - i)  # Default 3, ajuster si besoin
        # Mais si un mot est trop long, rduire le groupe
        total_len = sum(len(relevant[i + j]["word"]) for j in range(group_size))
        if total_len > 50 and group_size > 2:  # Lignes trop longues
            group_size = 2

        group = relevant[i : i + group_size]
        for j in range(1, len(group)):
            if group[j]["start"] - group[j - 1]["end"] > 0.5:
                group = group[:j]
                group_size = j
                break
        if not group:
            break

        s_t = format_ass_time(group[0]["start"])
        e_t = format_ass_time(min(clip_end - clip_start, max(group[-1]["end"], group[0]["start"] + 0.4)))
        text = " ".join(g["word"].strip() for g in group).replace("\n", " ")
        text = text.replace("\\", "").replace("{", "").replace("}", "")

        # Alterner styles tous les 5 mots pour effet visuel (v1.1.0)
        style = "Accent" if (event_count % 5) == 0 else "Default"
        events.append(f"Dialogue: 0,{s_t},{e_t},{style},,0,0,0,,{text}")
        event_count += 1
        i += group_size

    ass_path.write_text(header + "\n".join(events) + "\n", encoding="utf-8")


def get_overlay_coords(position: str, meme_w: int = 640, meme_h: int = 480) -> tuple[str, str]:
    """Retourne les expressions FFmpeg (x, y) sur une toile 1080x1920 avec safe margins."""
    safe_margin_x = 60  # Margin pour notifications OS
    safe_margin_y = 100  # Margin pour icnes/barres

    positions = {
        # Coin infrieur droit (position par dfaut, plus visible)
        "bottom_right": (f"W-w-{safe_margin_x}", f"H-h-{safe_margin_y}"),
        # Coin suprieur droit
        "top_right": (f"W-w-{safe_margin_x}", f"{safe_margin_y}"),
        # Coin infrieur gauche
        "bottom_left": (f"{safe_margin_x}", f"H-h-{safe_margin_y}"),
        # Coin suprieur gauche
        "top_left": (f"{safe_margin_x}", f"{safe_margin_y}"),
        # Centre vertical, droit
        "center_right": (f"W-w-{safe_margin_x}", f"(H-h)/2"),
        # Centre vertical, gauche
        "center_left": (f"{safe_margin_x}", f"(H-h)/2"),
        # Centre complet (moins recommand, peut couvrir le texte)
        "center": (f"(W-w)/2", f"(H-h)/2"),
    }
    return positions.get(position, positions["bottom_right"])


def _merge_with_crossfades(part_files: list[Path], output_path: Path, crossfades: list[dict], expected_duration: float) -> None:
    """Fusionne les segments vido avec des transitions crossfade en appliquant des filtres fade."""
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
        "-c:v", "libx264", "-preset", "fast", "-crf", "20",
        "-c:a", "aac", "-b:a", "192k",
        str(output_path),
    ]
    run_ffmpeg(cmd)
    print(f"[Crossfades] Segments fusionns avec transitions")



def render_clip_with_ffmpeg(
    source_video: Path,
    clip_info: dict,
    plan: dict,
    words_data: list[dict],
    output_path: Path,
    detected_camera: dict | None = None,
) -> None:
    """Dcoupe les segments, tlcharge les mmes web si besoin, applique zooms/effets et exporte en 9:16."""
    clip_id = clip_info["clip_id"]
    validate_clip_times(clip_info, get_video_duration(source_video))
    base_start = float(clip_info["start_time"])
    expected_duration = validate_cut_times(
        plan.get("cuts_to_keep"), float(clip_info["end_time"]) - base_start
    )
    clip_work_dir = WORK_DIR / clip_id
    clip_work_dir.mkdir(parents=True, exist_ok=True)

    # Dtecte la webcam si elle n'a pas t fournie
    if detected_camera is None:
        print(f"[Camera Detection] Dtection automatique de la camra en cours pour {clip_id}...")
        detected_camera = detect_facecam(source_video)
        if detected_camera:
            print(f"[Camera Detection] Camra trouve: position ({detected_camera['cam_x']}, {detected_camera['cam_y']}), "
                  f"taille {detected_camera['cam_w']}x{detected_camera['cam_h']}")
        else:
            print(f"[Camera Detection] Pas de camra dtecte, utilisation du cadrage par dfaut")

    # 1. Dcouper chaque segment de jump-cut et le concatner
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
            "-c:v", "libx264", "-preset", "fast", "-crf", "20",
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

    # 2. Gnrer le fichier de sous-titres .ass
    ass_path = clip_work_dir / "subs.ass"
    cuts = plan["cuts_to_keep"]
    mapped_words = []
    for word in words_data:
        for start, end in _map_interval_to_cuts(
            float(word["start"]) - base_start, float(word["end"]) - base_start, cuts
        ):
            mapped_words.append({"word": word["word"], "start": start, "end": end})
    mapped_words.sort(key=lambda word: word["start"])
    build_ass_subtitles(mapped_words, 0.0, expected_duration, ass_path)
    ass_escaped = ass_path.as_posix().replace(":", "\\:")

    # 3. Prparer les entres FFmpeg (vido source + mmes locaux ou web + SFX) - v1.1.1 Fix MP4 memes
    inputs = ["-i", str(merged_raw)]
    input_idx = 1

    valid_overlays = []
    for ov in plan.get("overlays", []):
        overlay_time = float(ov.get("time", 0.0))
        overlay_duration = max(0.3, float(ov.get("duration", 2.0)))
        mapped_overlay = _map_interval_to_cuts(overlay_time, overlay_time + overlay_duration, cuts)
        if not mapped_overlay or not any(float(cut["start"]) <= overlay_time < float(cut["end"]) for cut in cuts):
            print(f"[Overlay] Ignore : debut hors des segments conserves ({overlay_time:.2f}s)")
            continue
        start_t, end_t = mapped_overlay[0]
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
                "meme_idx": meme_idx,
                "sfx_idx": sfx_idx,
            })

    # 4. Construire le graphe de filtres vido (Cadrage 9:16 + Zooms + Mmes + Sous-titres)

    # Appliquer color grading automatique (enhancement)
    color_enhance = "eq=brightness=0.01:contrast=1.03:saturation=1.04"

    cam_zoom_expr = "1.0"
    game_zoom_expr = "1.0"
    for z in plan.get("zoom_events", []):
        z_start = float(z.get("start", 0.0))
        z_end = float(z.get("end", 0.0))

        # Validation des zooms
        if not (0 <= z_start < z_end):
            print(f"[Validation] WARN  Zoom invalide ignor: start={z_start}, end={z_end}")
            continue
        scale = min(1.35, max(1.0, float(z.get("scale", 1.12))))
        target = z.get("target", "facecam")
        for mapped_start, mapped_end in _map_interval_to_cuts(z_start, z_end, cuts):
            if target == "gameplay":
                game_zoom_expr = f"if(between(t,{mapped_start:.3f},{mapped_end:.3f}),{scale:.2f},{game_zoom_expr})"
            else:
                cam_zoom_expr = f"if(between(t,{mapped_start:.3f},{mapped_end:.3f}),{scale:.2f},{cam_zoom_expr})"

    cam_zoom = (f",scale=w='trunc(iw*({cam_zoom_expr})/2)*2':h='trunc(ih*({cam_zoom_expr})/2)*2':eval=frame,"
                "crop=1080:624:(iw-ow)/2:(ih-oh)/2") if cam_zoom_expr != "1.0" else ""
    game_zoom = (f",scale=w='trunc(iw*({game_zoom_expr})/2)*2':h='trunc(ih*({game_zoom_expr})/2)*2':eval=frame,"
                 "crop=1080:1296:(iw-ow)/2:(ih-oh)/2") if game_zoom_expr != "1.0" else ""
    
    # Utilise la dtection de camra ou les coordonnes par dfaut
    if detected_camera:
        facecam_crop_spec = (
            f"iw*{detected_camera['cam_w'] / 1920:.6f}:ih*{detected_camera['cam_h'] / 1080:.6f}:"
            f"iw*{detected_camera['cam_x'] / 1920:.6f}:ih*{detected_camera['cam_y'] / 1080:.6f}"
        )
    else:
        facecam_crop_spec = FACECAM_CROP
    
    filter_parts = [
        f"[0:v]crop={_clamped_crop(facecam_crop_spec)},"
        f"scale=1080:624:force_original_aspect_ratio=increase,crop=1080:624{cam_zoom},"
        f"{color_enhance}[cam]",
        f"[0:v]crop={_clamped_crop(GAMEPLAY_CROP)},"
        f"scale=1080:1296:force_original_aspect_ratio=increase,crop=1080:1296{game_zoom},"
        f"{color_enhance}[game]",
        f"[cam][game]vstack=inputs=2[base_v]",
    ]

    current_v = "base_v"
    meme_w, meme_h = 720, 540
    for idx, ov in enumerate(valid_overlays):
        if ov["meme_idx"] is not None:
            x_expr, y_expr = get_overlay_coords(ov["position"], meme_w, meme_h)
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
                f"[{current_v}][{m_scaled}]overlay=x={x_expr}:y={y_expr}:enable='between(t,{start_t:.3f},{end_t:.3f})':shortest=1[{next_v}]"
            )
            current_v = next_v

    filter_parts.append(f"[{current_v}]subtitles='{ass_escaped}'[vout]")

    # 5. Construire le mixage audio (Voix originale + SFX dcals) - v1.1.1 Fix use standard filters
    audio_maps = []

    # tape 1: Audio original avec normalisation basique (volume + normalisation loudness)
    # Note: 'anorm' n'existe pas dans toutes les versions FFmpeg
    # Utiliser 'loudnorm' (EBU R128) ou 'volume' selon dispo
    sfx_streams = ["[0:a]"]

    for idx, ov in enumerate(valid_overlays):
        if ov["sfx_idx"] is not None:
            delay_ms = int(ov["time"] * 1000)
            s_normalized = f"sfx_norm_{idx}"
            s_delayed = f"sfx_d_{idx}"

            # tape 2: SFX normalis (volume de base)
            filter_parts.append(
                f"[{ov['sfx_idx']}:a]volume=1.0[{s_normalized}]"
            )

            # tape 3: Appliquer volume + dlai avec output label
            filter_parts.append(
                f"[{s_normalized}]volume=0.6,adelay={delay_ms}|{delay_ms}[{s_delayed}]"
            )
            sfx_streams.append(f"[{s_delayed}]")

    if len(sfx_streams) > 1:
        # Preserve the voice level while limiting peaks from overlapping effects.
        filter_parts.append(
            f"{''.join(sfx_streams)}amix=inputs={len(sfx_streams)}:duration=first:normalize=0,"
            f"alimiter=limit=0.95:level=0[aout]"
        )
        audio_maps = ["-map", "[aout]"]
    else:
        audio_maps = ["-map", "0:a?"]

    with tempfile.NamedTemporaryFile(suffix=".mp4", dir=output_path.parent, delete=False) as temp_file:
        temp_path = Path(temp_file.name)
    try:
        # v1.1.0 - CRF Profile Selection with intelligent preset
        profile = CRF_PROFILES.get(export_profile, CRF_PROFILES["balanced"])
        print(f"[Render] Export profile: {export_profile} - {profile['desc']}")

        cmd_final = [
            "ffmpeg", "-y",
            *inputs,
            "-filter_complex", ";".join(filter_parts),
            "-map", "[vout]",
            *audio_maps,
            "-c:v", "libx264",
            "-preset", profile["preset"],
            "-crf", str(profile["crf"]),
            "-c:a", "aac",
            "-b:a", profile["audio"],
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
    print(f"[OK] Clip export : {output_path.name}")


# ==========================================
# PIPELINE PRINCIPAL
# ==========================================
def process_vod(video_path: Path, chat_json_path: Path | None = None) -> None:
    chat_peaks = detect_chat_peaks(chat_json_path)
    words_data = transcribe_video(video_path)
    agent1_input = format_transcript_for_agent1(words_data, chat_peaks)

    clips = run_agent_1(agent1_input, video_duration=get_video_duration(video_path))
    print(f"[Agent 1] {len(clips)} clip(s) dtect(s).")

    # Dtecte la camra une seule fois pour toute la vido
    print("[Dtection] Analyse de la vido pour dtecter la camra automatiquement...")
    detected_camera = detect_facecam(video_path)
    
    used_assets = {"memes": set(), "sfx": set()}
    assets = get_available_assets()
    
    for clip_idx, clip in enumerate(clips, 1):
        clip_id = clip.get("clip_id", "clip")
        print(f"\n--- Clip {clip_idx}/{len(clips)}: {clip_id} - {clip.get('hook_title', '')} ---")
        
        plan = run_agent_2(clip, words_data, assets, used_assets=used_assets)
        (WORK_DIR / f"{clip_id}_plan.json").write_text(
            json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        # Enregistre les assets utiliss pour viter les doublons
        for overlay in plan.get("overlays", []):
            meme = overlay.get("meme_file", "").strip()
            if meme:
                used_assets["memes"].add(meme)
            sfx = overlay.get("sfx_file", "").strip()
            if sfx:
                used_assets["sfx"].add(sfx)

        safe_title = "".join(c if c.isalnum() or c in ("_", "-") else "_" for c in clip.get("hook_title", clip_id))
        out_file = OUTPUT_DIR / f"{clip_id}_{safe_title[:40]}.mp4"
        render_clip_with_ffmpeg(video_path, clip, plan, words_data, out_file, detected_camera=detected_camera)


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
