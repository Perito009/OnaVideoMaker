"""Collecte locale et horodatage des événements League of Legends."""
import json
import math
import os
import base64
import queue
import re
import subprocess
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path

import av
import cv2
import requests
import urllib3


LIVE_URL = "https://127.0.0.1:2999/liveclientdata"


def _read_number(value, name):
    if isinstance(value, bool):
        raise ValueError(f"{name} invalide.")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} invalide.") from exc
    if not math.isfinite(result) or result < 0:
        raise ValueError(f"{name} invalide.")
    return result


def read_live_events(session):
    """Lit l'API locale sans conserver les noms des joueurs."""
    data = {}
    with urllib3.warnings.catch_warnings():
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        for endpoint in ("gamestats", "eventdata"):
            response = session.get(
                f"{LIVE_URL}/{endpoint}", timeout=3, verify=False, allow_redirects=False
            )
            if 300 <= response.status_code < 400:
                raise ValueError("Redirection refusée pour l'API locale LoL.")
            response.raise_for_status()
            data[endpoint] = response.json()
    now = _read_number(data["gamestats"]["gameTime"], "Horloge de partie")
    events = []
    for event in data["eventdata"]["Events"]:
        if event.get("EventName") != "ChampionKill":
            continue
        timestamp = _read_number(event["EventTime"], "Horodatage d'événement")
        if timestamp <= now + 1:
            events.append({
                "id": event["EventID"],
                "time": timestamp,
                "type": "kill",
                "assists": len(event.get("Assisters", [])),
            })
    return now, events


def save_events(path: Path, events: list[dict]) -> None:
    payload = json.dumps({"source": "league_live", "events": events}, ensure_ascii=False, indent=2)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(payload)
        except OSError:
            temporary.unlink(missing_ok=True)
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def monitor_live_events(path: Path, stop: threading.Event, on_update) -> None:
    """Sauvegarde régulièrement les événements de la partie jusqu'à l'arrêt demandé."""
    session = requests.Session()
    session.trust_env = False
    previous_time = None
    collected = {}
    try:
        while not stop.is_set():
            game_time, events = read_live_events(session)
            if previous_time is not None and game_time + 2 < previous_time:
                raise ValueError("L'horloge du jeu a reculé : suivi interrompu pour éviter une mauvaise synchronisation.")
            previous_time = game_time
            for event in events:
                collected[event["id"]] = event
            ordered = sorted(collected.values(), key=lambda event: event["time"])
            save_events(path, ordered)
            on_update(game_time, len(ordered))
            stop.wait(1)
    finally:
        session.close()


def load_video_events(path: Path, game_start: float, video_duration: float) -> list[dict]:
    """Convertit l'horloge du jeu en secondes relatives à la vidéo."""
    start = _read_number(game_start, "Début vidéo")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Impossible de lire les événements : {exc}") from exc
    if not isinstance(data, dict) or data.get("source") != "league_live" or not isinstance(data.get("events"), list):
        raise ValueError("Fichier d'événements League of Legends invalide.")
    result = []
    for event in data["events"]:
        if not isinstance(event, dict) or event.get("type") != "kill":
            raise ValueError("Événement League of Legends invalide.")
        time = _read_number(event.get("time"), "Horodatage d'événement") - start
        assists = event.get("assists")
        if isinstance(assists, bool) or not isinstance(assists, int) or assists < 0:
            raise ValueError("Nombre d'assistances invalide.")
        if 0 <= time < video_duration:
            result.append({"time": time, "type": "kill", "assists": assists})
    return sorted(result, key=lambda event: event["time"])


def add_event_clips(clips: list[dict], events: list[dict], duration: float) -> list[dict]:
    """Regroupe les extraits liés aux événements sans chevauchement."""
    groups = []
    for event in sorted(events, key=lambda item: item["time"]):
        t = _read_number(event["time"], "Horodatage d'événement")
        if t >= duration:
            raise ValueError("Événement hors de la vidéo.")
        if groups and t - groups[-1][-1] <= 15 and t - groups[-1][0] <= 45:
            groups[-1].append(t)
        else:
            groups.append([t])
    if not groups:
        return list(clips)

    intervals = [
        {"start": float(clip["start_time"]), "end": float(clip["end_time"]), "clip": clip}
        for clip in clips
    ]
    for group in groups:
        intervals.append({
            "start": max(0.0, group[0] - 75.0),
            "end": min(duration, group[-1] + 8.0),
            "group": group,
        })
    intervals.sort(key=lambda item: item["start"])

    components = []
    for interval in intervals:
        if components and interval["start"] < components[-1]["end"]:
            components[-1]["end"] = max(components[-1]["end"], interval["end"])
            components[-1]["items"].append(interval)
        else:
            components.append({"start": interval["start"], "end": interval["end"], "items": [interval]})

    used_ids = {clip.get("clip_id") for clip in clips}
    result = []
    for component in components:
        items = component["items"]
        event_items = [item for item in items if "group" in item]
        if not event_items:
            result.extend(item["clip"] for item in items)
            continue
        available = [item for item in items if "clip" in item]
        start = component["start"]
        while start < component["end"]:
            end = min(start + 180.0, component["end"])
            for item in event_items:
                first, last = item["group"][0], item["group"][-1]
                if first < end < min(duration, last + 8.0):
                    previous_end = max((min(duration, other["group"][-1] + 8.0)
                                        for other in event_items if other["group"][-1] < first),
                                       default=start)
                    candidate = max(item["start"], previous_end)
                    end = candidate if start < candidate < first else first
                    break

            source = next((item for item in available if item["start"] < end and item["end"] > start), None)
            if source:
                clip = dict(source["clip"])
                available.remove(source)
                action_start = clip.get("action_start_time")
                if action_start is not None and not start <= float(action_start) < end:
                    clip.pop("action_start_time")
            else:
                number = 1
                while f"clip_game_{number:02d}" in used_ids:
                    number += 1
                clip_id = f"clip_game_{number:02d}"
                used_ids.add(clip_id)
                clip = {
                    "clip_id": clip_id, "hook_title": "Action de jeu", "viral_score": 0,
                    "reason": "Événement de jeu repéré localement ; début du combat non confirmé.",
                }
            clip.update(start_time=start, end_time=end, protected_game_event=True)
            result.append(clip)
            start = end
    return result


def _is_kill_announcement(text: str) -> bool:
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(char for char in text if not unicodedata.combining(char))
    return bool(re.search(
        r"\b(has slain|you have slain|enemy slain|ally slain|double kill|triple kill|"
        r"quadra kill|penta kill|ennemi tue|allie tue|a tue|double elimination|"
        r"triple elimination|quadruple elimination|pentakill)\b", text))


def detect_video_events(video_path: Path, check_cancel) -> list[dict]:
    """Repère approximativement les annonces de kill visibles, sans envoyer les images."""
    if sys.platform != "win32":
        raise RuntimeError("La détection visuelle League of Legends nécessite Windows OCR.")
    from main import RESOURCE_DIR, _NO_WINDOW

    script = RESOURCE_DIR / "lol_ocr.ps1"
    if not script.is_file():
        raise RuntimeError("Le composant Windows OCR de l'application est introuvable.")
    process = subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-File", str(script)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        creationflags=_NO_WINDOW,
    )
    output = queue.Queue()

    def read_output():
        for line in process.stdout:
            output.put(line)
        output.put(None)

    threading.Thread(target=read_output, daemon=True).start()

    def read_line():
        try:
            line = output.get(timeout=30)
        except queue.Empty as exc:
            raise RuntimeError("Windows OCR ne répond pas.") from exc
        if line is None:
            error = process.stderr.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Windows OCR a échoué : {error.strip()}")
        return line.decode("utf-8").strip()

    events = []
    try:
        if read_line() != "READY":
            raise RuntimeError("Initialisation de Windows OCR invalide.")
        with av.open(str(video_path)) as container:
            stream = container.streams.video[0]
            next_sample = 0.0
            for frame in container.decode(stream):
                check_cancel()
                if frame.time is None or frame.time < next_sample:
                    continue
                next_sample = frame.time + 2.0
                image = frame.to_ndarray(format="bgr24")
                height, width = image.shape[:2]
                crop = image[:height // 3, width // 4:3 * width // 4]
                crop = cv2.resize(crop, (960, 360), interpolation=cv2.INTER_CUBIC)
                ok, encoded = cv2.imencode(".png", crop)
                if not ok:
                    raise RuntimeError("Impossible de préparer une image pour Windows OCR.")
                process.stdin.write(base64.b64encode(encoded.tobytes()) + b"\n")
                process.stdin.flush()
                texts = json.loads(read_line())
                if any(_is_kill_announcement(text) for text in texts):
                    if not events or frame.time - events[-1]["time"] >= 4:
                        events.append({"time": float(frame.time), "type": "kill_visuel", "assists": None})
    finally:
        if process.stdin:
            process.stdin.close()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.stdout:
            process.stdout.close()
        if process.stderr:
            process.stderr.close()
    return events
