"""Interface Windows native (PySide6) pour OnaVideoMaker."""
import json
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path

import requests
from PySide6.QtCore import QObject, QThread, QTimer, QUrl, Signal, Qt
from PySide6.QtGui import QDesktopServices, QPixmap, QFont
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget,
    QScrollArea, QDialog, QDialogButtonBox,
)

# Doit rester AVANT l'import du pipeline : en mode fenêtré sys.stdout peut être None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import main as pipeline  # noqa: E402
from llm_providers import PROVIDERS, create_client  # noqa: E402

APP_NAME = "OnaVideoMaker"
APP_VERSION = "1.1.0"
LOW_VIRAL_SCORE_THRESHOLD = 7.0
LATEST_RELEASE_API = "https://api.github.com/repos/Perito009/OnaVideoMaker/releases/latest"
LATEST_INSTALLER_URL = "https://github.com/Perito009/OnaVideoMaker/releases/latest/download/OnaVideoMaker-Setup.exe"
SETTINGS_FILE = Path(os.getenv("APPDATA", Path.home())) / APP_NAME / "settings.json"


class FileDropEdit(QLineEdit):
    def __init__(self, extensions: set[str], parent=None):
        super().__init__(parent)
        self.extensions = extensions
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        if any(
            url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in self.extensions
            for url in event.mimeData().urls()
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile()) if url.isLocalFile() else None
            if path and path.suffix.lower() in self.extensions:
                self.setText(str(path))
                event.acceptProposedAction()
                return
        event.ignore()


def load_settings() -> dict:
    try:
        return json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


class _LogStream:
    """Redirige les print() du pipeline vers l'interface."""

    def __init__(self, emit):
        self._emit = emit

    def write(self, text: str) -> int:
        if text.strip():
            self._emit(text.rstrip())
        return len(text)

    def flush(self) -> None:
        pass


class UpdateChecker(QObject):
    completed = Signal(str, str)

    def run(self) -> None:
        try:
            response = requests.get(
                LATEST_RELEASE_API,
                headers={"Accept": "application/vnd.github+json", "User-Agent": APP_NAME},
                timeout=(2, 3),
            )
            response.raise_for_status()
            release = response.json()
            if not isinstance(release, dict):
                raise ValueError("Réponse GitHub invalide.")
            tag = release.get("tag_name")
            if not isinstance(tag, str) or not tag:
                raise ValueError("La release GitHub ne contient pas de numéro de version.")
            self.completed.emit(tag, "")
        except (requests.RequestException, ValueError) as exc:
            self.completed.emit("", str(exc))


def _version_parts(version: str) -> tuple[int, ...] | None:
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", version.strip())
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def _is_newer_version(candidate: str, current: str) -> bool:
    candidate_parts = _version_parts(candidate)
    current_parts = _version_parts(current)
    if candidate_parts is None or current_parts is None:
        return False
    width = max(len(candidate_parts), len(current_parts))
    return candidate_parts + (0,) * (width - len(candidate_parts)) > (
        current_parts + (0,) * (width - len(current_parts))
    )


class Cancelled(Exception):
    pass


class CameraPreviewDialog(QDialog):
    """Fenêtre de prévisualisation de la caméra avec représentation visuelle."""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Prévisualisation de la position caméra")
        self.setStyleSheet("""
            QDialog { background: #111827; }
            QLabel { color: #e5e7eb; }
        """)
        
        layout = QVBoxLayout(self)
        layout.setSpacing(15)
        
        self.canvas = QLabel()
        self.canvas.setMinimumSize(600, 450)
        self.canvas.setStyleSheet("background: #000; border: 1px solid #444;")
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.canvas)
        
        info_label = QLabel("Représentation de la position de votre caméra (en blanc) sur votre video 1920x1080")
        info_label.setStyleSheet("color: #9ca3af; font-size: 11px;")
        layout.addWidget(info_label)
        
        ok_btn = QPushButton("Fermer")
        ok_btn.clicked.connect(self.accept)
        layout.addWidget(ok_btn)
        
        self.setGeometry(100, 100, 700, 550)
    
    def update_preview(self, cam_w: int, cam_h: int, cam_x: int, cam_y: int):
        """Génère et affiche un aperçu de la caméra."""
        from PySide6.QtGui import QPainter, QColor, QBrush, QPen
        
        pixmap = QPixmap(600, 450)
        pixmap.fill(QColor("#000000"))
        
        scale_x = 600 / 1920
        scale_y = 450 / 1080
        
        x = cam_x * scale_x
        y = cam_y * scale_y
        w = cam_w * scale_x
        h = cam_h * scale_y
        
        painter = QPainter(pixmap)
        painter.fillRect(int(x), int(y), int(w), int(h), QBrush(QColor("#ffffff")))
        pen = QPen(QColor("#00ff00"), 2)
        painter.setPen(pen)
        painter.drawRect(int(x), int(y), int(w), int(h))
        painter.end()
        
        self.canvas.setPixmap(pixmap)


class Worker(QObject):
    log = Signal(str)
    progress = Signal(int)
    clip_done = Signal(str)
    finished = Signal(bool, str)
    cam_detected = Signal(dict)
    low_potential = Signal(str)

    def __init__(self, video: Path, chat: Path | None, cfg: dict):
        super().__init__()
        self.video, self.chat, self.cfg = video, chat, cfg
        self._cancel = False
        self._low_potential_ack = threading.Event()

    def cancel(self) -> None:
        self._cancel = True

    def acknowledge_low_potential(self) -> None:
        self._low_potential_ack.set()

    def _notify_low_potential(self, message: str) -> None:
        app = QApplication.instance()
        if app and QThread.currentThread() != app.thread():
            self._low_potential_ack.clear()
            self.low_potential.emit(message)
            self._low_potential_ack.wait()
        else:
            self.low_potential.emit(message)

    def _check(self) -> None:
        if self._cancel:
            raise Cancelled()

    def run(self) -> None:
        old_stdout = sys.stdout
        sys.stdout = _LogStream(self.log.emit)
        try:
            cfg = self.cfg
            llm_client = create_client(cfg["provider"], cfg["llm_key"])
            pipeline.GIPHY_API_KEY = cfg["giphy_key"]
            if cfg.get("auto_cam"):
                self.log.emit("Détection automatique de la webcam…")
                detected = pipeline.detect_facecam(self.video)
                if detected:
                    cfg.update(detected)
                    self.cam_detected.emit(detected)
                    self.log.emit("Webcam détectée : {cam_w}x{cam_h} en ({cam_x}, {cam_y}).".format(**detected))
                else:
                    self.log.emit("Webcam non détectée : utilisation des réglages manuels.")
            # Les réglages sont exprimés sur une base 1920x1080 ; on les rend indépendants de la résolution réelle.
            pipeline.FACECAM_CROP = (f"iw*{cfg['cam_w'] / 1920:.5f}:ih*{cfg['cam_h'] / 1080:.5f}:"
                                     f"iw*{cfg['cam_x'] / 1920:.5f}:ih*{cfg['cam_y'] / 1080:.5f}")

            self.log.emit("Étape 1/4 : analyse du chat")
            peaks = pipeline.detect_chat_peaks(self.chat)
            self.progress.emit(5)
            self._check()

            self.log.emit("Étape 2/4 : transcription Whisper (peut être long)")
            self.log.emit(
                f"Whisper « {cfg['whisper_size']} » — {cfg['cpu_threads']} cœur(s) CPU configuré(s)."
            )
            words = pipeline.transcribe_video(
                self.video, cfg["whisper_size"], cfg["device"], cfg["cpu_threads"]
            )
            self.log.emit(f"{len(words)} mots horodatés.")
            self.progress.emit(30)
            self._check()

            self.log.emit("Étape 3/4 : Agent 1 (sélection des moments)")
            video_duration = pipeline.get_video_duration(self.video)
            clips = pipeline.run_agent_1(
                pipeline.format_transcript_for_agent1(words, peaks),
                llm_client=llm_client, model_name=cfg["model"],
                video_duration=video_duration,
            )
            self.progress.emit(40)
            if not clips:
                clip_duration = min(35.0, video_duration)
                if clip_duration <= 0:
                    raise ValueError("Impossible de créer un extrait : durée vidéo invalide.")
                if peaks:
                    peak = max(peaks, key=lambda item: item.get("hype_score", 0))
                    center = (peak["start_sec"] + peak["end_sec"]) / 2
                elif words:
                    center = (words[0]["start"] + words[-1]["end"]) / 2
                else:
                    center = video_duration / 2
                start = max(0.0, min(center - clip_duration / 2, video_duration - clip_duration))
                clips = [{
                    "clip_id": "clip_01",
                    "start_time": start,
                    "end_time": start + clip_duration,
                    "hook_title": "Extrait de secours",
                    "viral_score": 0,
                    "reason": "Extrait de secours : le LLM n'a proposé aucun moment.",
                }]
                self.log.emit("Aucun extrait proposé par le LLM : création d’un extrait de secours.")
                self._notify_low_potential(
                    "Le LLM n'a trouvé aucun extrait à fort potentiel. "
                    "Le montage va continuer avec un extrait de secours."
                )
            elif all(
                not isinstance(clip.get("viral_score"), (int, float))
                or clip["viral_score"] < LOW_VIRAL_SCORE_THRESHOLD
                for clip in clips
            ):
                self._notify_low_potential(
                    "Le LLM estime que les extraits sélectionnés ont un faible potentiel viral. "
                    "Le montage va continuer malgré cette évaluation."
                )

            self.log.emit(f"Étape 4/4 : montage de {len(clips)} clip(s)")
            used_assets = {"memes": set(), "sfx": set()}
            for i, clip in enumerate(clips):
                self._check()
                clip_id = clip.get("clip_id", f"clip_{i + 1:02d}")
                title = clip.get("hook_title", clip_id)
                self.log.emit(f"[{i + 1}/{len(clips)}] Préparation du plan de montage : {clip_id} — {title}")
                plan = pipeline.run_agent_2(
                    clip, words, pipeline.get_available_assets(),
                    used_assets=used_assets,
                    llm_client=llm_client, model_name=cfg["model"],
                )
                (pipeline.WORK_DIR / f"{clip_id}_plan.json").write_text(
                    json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
                safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in title)[:40]
                out = pipeline.OUTPUT_DIR / f"{self.video.stem}_{clip_id}_{safe}.mp4"
                self.log.emit(f"[{i + 1}/{len(clips)}] Rendu vidéo FFmpeg en cours…")
                camera = {key: cfg[key] for key in ("cam_w", "cam_h", "cam_x", "cam_y")}
                pipeline.render_clip_with_ffmpeg(self.video, clip, plan, words, out, camera)
                for overlay in plan.get("overlays", []):
                    if overlay.get("meme_file"):
                        used_assets["memes"].add(overlay["meme_file"])
                    if overlay.get("sfx_file"):
                        used_assets["sfx"].add(overlay["sfx_file"])
                self.clip_done.emit(str(out))
                self.progress.emit(40 + int(60 * (i + 1) / len(clips)))
            self.finished.emit(True, "Terminé !")
        except Cancelled:
            self.finished.emit(False, "Traitement annulé.")
        except Exception as exc:
            self.log.emit(traceback.format_exc())
            self.finished.emit(False, f"Erreur : {exc}")
        finally:
            sys.stdout = old_stdout


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OnaVideoMaker — Studio de clipping IA")
        self.resize(980, 720)
        self.settings = load_settings()
        self.thread: QThread | None = None
        self.worker: Worker | None = None
        self.update_thread: QThread | None = None
        self.update_worker: UpdateChecker | None = None

        root = QWidget()
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)

        # --- Colonne configuration ---
        cfg_box = QGroupBox("Configuration")
        form = QFormLayout(cfg_box)
        saved_provider = self.settings.get("provider", "OpenAI")
        self._provider = saved_provider if saved_provider in PROVIDERS else "OpenAI"
        self._llm_keys = dict(self.settings.get("llm_keys", {}))
        if "openai_key" in self.settings and "OpenAI" not in self._llm_keys:
            self._llm_keys["OpenAI"] = self.settings["openai_key"]
        self._llm_models = {self._provider: self.settings.get("model", PROVIDERS[self._provider]["models"][0])}
        self.provider = QComboBox()
        self.provider.addItems(list(PROVIDERS))
        self.provider.setCurrentText(self._provider)
        self.llm_key = QLineEdit(self._key_for_provider(self._provider))
        self.llm_key.setEchoMode(QLineEdit.Password)
        self.giphy_key = QLineEdit(self.settings.get("giphy_key", os.getenv("GIPHY_API_KEY", "")))
        self.giphy_key.setEchoMode(QLineEdit.Password)
        self.remember = QCheckBox("Mémoriser les clés sur ce PC")
        self.remember.setChecked(self.settings.get("remember", False))
        self.model = QComboBox()
        self.model.setEditable(True)
        self.model.addItems(PROVIDERS[self._provider]["models"])
        self.model.setCurrentText(self._llm_models[self._provider])
        self.model.setToolTip("Choisis un modèle proposé ou saisis un identifiant compatible avec le fournisseur.")
        self.provider.currentTextChanged.connect(self._change_provider)
        self.device = QComboBox()
        self.device.addItems(["auto", "cuda", "cpu"])
        self.device.setCurrentText(self.settings.get("device", "auto"))
        self.whisper = QComboBox()
        self.whisper.addItems(["small", "medium", "large-v3"])
        self.whisper.setCurrentText(self.settings.get("whisper_size", "medium"))
        self.cpu_threads = QSpinBox()
        self.cpu_threads.setRange(1, os.cpu_count() or 1)
        self.cpu_threads.setValue(min(int(self.settings.get("cpu_threads", os.cpu_count() or 1)), os.cpu_count() or 1))
        self.cpu_threads.setToolTip("Nombre de cœurs utilisés pour la transcription CPU.")
        form.addRow("Fournisseur LLM", self.provider)
        form.addRow("Clé API LLM *", self.llm_key)
        form.addRow("Clé Giphy", self.giphy_key)
        form.addRow("", self.remember)
        form.addRow("Modèle LLM", self.model)
        form.addRow("Whisper", self.whisper)
        form.addRow("Matériel", self.device)
        form.addRow("Cœurs CPU Whisper", self.cpu_threads)

        self.auto_cam = QCheckBox("Détecter automatiquement la webcam")
        self.auto_cam.setToolTip("Repère le visage dans la vidéo au lancement. Décoche pour régler la zone à la main.")
        self.auto_cam.setChecked(bool(self.settings.get("auto_cam", False)))
        form.addRow("", self.auto_cam)

        self.cam = {}
        self.camera_preview_dialog = None
        for key, label, default, hi in (("cam_w", "Webcam largeur", 330, 1920), ("cam_h", "Webcam hauteur", 280, 1080),
                                        ("cam_x", "Webcam X", 1320, 1920), ("cam_y", "Webcam Y", 800, 1080)):
            sb = QSpinBox()
            sb.setRange(0, hi)
            sb.setSingleStep(10)
            sb.setValue(int(self.settings.get(key, default)))
            sb.valueChanged.connect(self._on_camera_value_changed)
            self.cam[key] = sb
            form.addRow(label, sb)
        self.auto_cam.toggled.connect(self._on_auto_cam_toggled)
        self._on_auto_cam_toggled(self.auto_cam.isChecked())

        btn_camera_preview = QPushButton("👁 Prévisualiser la caméra")
        btn_camera_preview.setToolTip("Affiche un aperçu de la position de votre caméra")
        btn_camera_preview.clicked.connect(self._show_camera_preview)
        form.addRow(btn_camera_preview)

        btn_assets = QPushButton("Ouvrir le dossier des mèmes / SFX")
        btn_assets.clicked.connect(lambda: self._open(pipeline.MEMES_DIR.parent))
        form.addRow(btn_assets)

        # --- Colonne principale ---
        right = QVBoxLayout()
        self.video_edit = FileDropEdit({".mp4", ".mkv", ".mov"})
        self.video_edit.setPlaceholderText("VOD (.mp4, .mkv, .mov) — glisse-dépose ici")
        self.video_edit.textChanged.connect(self._on_video_path_changed)
        b_video = QPushButton("Parcourir…")
        b_video.clicked.connect(self._pick_video)
        self.chat_edit = FileDropEdit({".json"})
        self.chat_edit.setPlaceholderText("Chat Twitch .json (optionnel) — glisse-dépose ici")
        b_chat = QPushButton("Parcourir…")
        b_chat.clicked.connect(self._pick_chat)
        for edit, btn in ((self.video_edit, b_video), (self.chat_edit, b_chat)):
            row = QHBoxLayout()
            row.addWidget(edit)
            row.addWidget(btn)
            right.addLayout(row)
        self.video_info = QLabel("Glisse une vidéo ici ou sélectionne-la pour afficher ses informations.")
        self.video_info.setObjectName("videoInfo")
        right.addWidget(self.video_info)

        row = QHBoxLayout()
        self.start_btn = QPushButton("Lancer les agents IA et monter les clips")
        self.start_btn.clicked.connect(self._start)
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        row.addWidget(self.start_btn, 1)
        row.addWidget(self.cancel_btn)
        right.addLayout(row)

        self.progress_title = QLabel("Prêt pour le montage")
        self.progress_title.setObjectName("progressTitle")
        right.addWidget(self.progress_title)
        self.update_status = QLabel(f"OnaVideoMaker v{APP_VERSION} — vérification des mises à jour…")
        self.update_status.setObjectName("updateStatus")
        right.addWidget(self.update_status)
        self.bar = QProgressBar()
        right.addWidget(self.bar)
        self.time_label = QLabel("Durée : 00:00   •   Temps restant : —")
        self.time_label.setObjectName("timeLabel")
        right.addWidget(self.time_label)
        self.logs = QPlainTextEdit()
        self.logs.setReadOnly(True)
        right.addWidget(self.logs, 2)

        right.addWidget(QLabel("Clips générés (double-clic pour lire) :"))
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda it: self._open(Path(it.data(256))))
        right.addWidget(self.results, 1)
        b_out = QPushButton("Ouvrir le dossier de sortie")
        b_out.clicked.connect(lambda: self._open(pipeline.OUTPUT_DIR))
        right.addWidget(b_out)

        layout.addWidget(cfg_box, 0)
        layout.addLayout(right, 1)
        self.elapsed_timer = QTimer(self)
        self.elapsed_timer.setInterval(1000)
        self.elapsed_timer.timeout.connect(self._update_elapsed)
        self._started_at = 0.0
        self.setStyleSheet("""
            QWidget { background: #0f172a; color: #e2e8f0; font-size: 13px; font-family: 'Segoe UI', Arial; }
            QGroupBox { background: #1e293b; border: 1px solid #334155; border-radius: 12px;
                        margin-top: 12px; padding: 14px 10px 10px; font-weight: 600; }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #93c5fd; }
            QLineEdit, QComboBox, QSpinBox, QPlainTextEdit, QListWidget {
                background: #0f172a; border: 1px solid #334155; border-radius: 7px; padding: 8px;
                selection-background-color: #3b82f6; color: #e2e8f0;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #3b82f6; outline: none;
            }
            QPushButton { background: #3730a3; border: 0; border-radius: 7px; padding: 9px 12px; 
                          color: #ffffff; font-weight: 500; }
            QPushButton:hover { background: #4c1d95; }
            QPushButton:pressed { background: #5b21b6; }
            QPushButton:disabled { color: #64748b; background: #1e293b; }
            QProgressBar { background: #0f172a; border: 0; border-radius: 6px; height: 14px;
                           text-align: center; }
            QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, 
                                                               stop:0 #3b82f6, stop:1 #8b5cf6); 
                                   border-radius: 6px; }
            QLabel#progressTitle { color: #60a5fa; font-size: 15px; font-weight: 600; padding-top: 5px; }
            QLabel#timeLabel { color: #94a3b8; padding-bottom: 4px; }
            QLabel#updateStatus { color: #94a3b8; font-size: 11px; }
            QLabel#videoInfo { color: #94a3b8; font-size: 11px; }
            QCheckBox { spacing: 8px; color: #e2e8f0; }
            QCheckBox::indicator { width: 18px; height: 18px; }
            QCheckBox::indicator:unchecked { background: #1e293b; border: 1px solid #334155; border-radius: 3px; }
            QCheckBox::indicator:checked { background: #3b82f6; border: 1px solid #3b82f6; }
        """)
        self._refresh_results()
        QTimer.singleShot(1200, self._check_for_updates)

    def _key_for_provider(self, provider: str) -> str:
        return self._llm_keys.get(provider, os.getenv(PROVIDERS[provider]["env_key"], ""))

    def _change_provider(self, provider: str) -> None:
        self._llm_keys[self._provider] = self.llm_key.text()
        self._llm_models[self._provider] = self.model.currentText()
        self._provider = provider
        self.llm_key.setText(self._key_for_provider(provider))
        self.model.clear()
        self.model.addItems(PROVIDERS[provider]["models"])
        self.model.setCurrentText(self._llm_models.get(provider, PROVIDERS[provider]["models"][0]))

    def _on_auto_cam_toggled(self, checked: bool) -> None:
        for sb in self.cam.values():
            sb.setEnabled(not checked)

    def _apply_detected_cam(self, values: dict) -> None:
        for key, value in values.items():
            self.cam[key].setValue(value)

    def _on_camera_value_changed(self) -> None:
        """Met à jour l'aperçu de la caméra en temps réel."""
        if self.camera_preview_dialog and self.camera_preview_dialog.isVisible():
            self.camera_preview_dialog.update_preview(
                self.cam["cam_w"].value(),
                self.cam["cam_h"].value(),
                self.cam["cam_x"].value(),
                self.cam["cam_y"].value()
            )

    def _show_camera_preview(self) -> None:
        """Affiche la fenêtre de prévisualisation de la caméra."""
        if not self.camera_preview_dialog:
            self.camera_preview_dialog = CameraPreviewDialog(self)
        
        self.camera_preview_dialog.update_preview(
            self.cam["cam_w"].value(),
            self.cam["cam_h"].value(),
            self.cam["cam_x"].value(),
            self.cam["cam_y"].value()
        )
        self.camera_preview_dialog.exec()

    def _check_for_updates(self) -> None:
        self.update_thread = QThread(self)
        self.update_worker = UpdateChecker()
        self.update_worker.moveToThread(self.update_thread)
        self.update_thread.started.connect(self.update_worker.run)
        self.update_worker.completed.connect(self._update_check_completed)
        self.update_worker.completed.connect(self.update_thread.quit)
        self.update_worker.completed.connect(self.update_worker.deleteLater)
        self.update_thread.start()

    def _update_check_completed(self, latest: str, error: str) -> None:
        if error:
            self.update_status.setText("Mise à jour non vérifiée (connexion indisponible).")
            return

        # Debug: log the version comparison
        print(f"[Version] Comparaison: latest=’{latest}’ vs installed=’{APP_VERSION}’")

        if _is_newer_version(latest, APP_VERSION):
            self.update_status.setText(f"Nouvelle version disponible : {latest}")
            choice = QMessageBox.question(
                self,
                f"{APP_NAME} — mise à jour disponible",
                f"La version {latest} est disponible (version installée : {APP_VERSION}).\n"
                "Voulez-vous ouvrir le téléchargement de l’installateur ?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if choice == QMessageBox.Yes:
                QDesktopServices.openUrl(QUrl(LATEST_INSTALLER_URL))
        else:
            self.update_status.setText(f"Application à jour — v{APP_VERSION}")

    @staticmethod
    def _format_duration(seconds: float) -> str:
        seconds = max(0, int(seconds))
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"

    def _update_elapsed(self) -> None:
        if not self._started_at:
            return
        elapsed = time.monotonic() - self._started_at
        percent = self.bar.value()
        remaining = "—"

        # Calculer le temps restant dès que possible (après 1%)
        # Éviter division par zéro et 100%
        if 1 <= percent < 100:
            # Estimation basée sur la progression actuelle
            remaining = self._format_duration(elapsed * (100 - percent) / percent)
        elif percent >= 100:
            # Montage/export en cours, pas d'estimation fiable
            remaining = "Finalisation..."

        self.time_label.setText(
            f"Durée écoulée : {self._format_duration(elapsed)}   •   "
            f"Temps restant estimé : {remaining}"
        )

    def _update_progress(self, value: int) -> None:
        self.bar.setValue(value)
        stages = (
            (5, "Analyse du chat"),
            (30, "Transcription audio"),
            (40, "Sélection des meilleurs moments"),
            (100, "Montage et export des clips"),
        )
        for threshold, title in stages:
            if value <= threshold:
                self.progress_title.setText(f"{title}  •  {value}%")
                break

    @staticmethod
    def _open(path: Path) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _pick_video(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Choisir une VOD", str(pipeline.INPUT_DIR),
                                           "Vidéos (*.mp4 *.mkv *.mov);;Tous (*.*)")
        if f:
            self.video_edit.setText(f)

    def _on_video_path_changed(self, value: str) -> None:
        if not value.strip():
            self.video_info.setText("Glisse une vidéo ici ou sélectionne-la pour afficher ses informations.")
            return
        video = Path(value.strip())
        try:
            size_mb = video.stat().st_size / (1024 * 1024)
        except OSError:
            self.video_info.setText("Fichier vidéo introuvable.")
            return
        self.video_info.setText(f"{video.name}  •  {size_mb:.1f} Mo")
        guess = video.with_suffix(".json")
        if guess.is_file() and not self.chat_edit.text().strip():
            self.chat_edit.setText(str(guess))

    def _pick_chat(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Choisir le chat", str(pipeline.INPUT_DIR), "JSON (*.json)")
        if f:
            self.chat_edit.setText(f)

    def _refresh_results(self) -> None:
        self.results.clear()
        for p in sorted(pipeline.OUTPUT_DIR.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
            self._add_result(str(p))

    def _add_result(self, path: str) -> None:
        from PySide6.QtWidgets import QListWidgetItem
        item = QListWidgetItem(Path(path).name)
        item.setData(256, path)
        self.results.insertItem(0, item)

    def _start(self) -> None:
        video = Path(self.video_edit.text().strip())
        if not video.is_file():
            QMessageBox.warning(self, APP_NAME, "Sélectionne une vidéo valide.")
            return
        if not self.llm_key.text().strip():
            QMessageBox.warning(self, APP_NAME, f"Renseigne ta clé API {self._provider}.")
            return
        if not self.model.currentText().strip():
            QMessageBox.warning(self, APP_NAME, "Renseigne un modèle LLM.")
            return

        # Tester la connexion LLM avant de lancer le traitement
        try:
            test_client = create_client(self._provider, self.llm_key.text().strip())
            test_client.chat.completions.create(
                model=self.model.currentText().strip(),
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1,
                timeout=(2, 5),
            )
        except Exception as exc:
            QMessageBox.critical(
                self, APP_NAME,
                f"Erreur de connexion {self._provider}:\n{exc}\n\n"
                f"Vérifiez votre clé API et votre connexion réseau."
            )
            return

        chat = Path(self.chat_edit.text().strip()) if self.chat_edit.text().strip() else None
        if chat and not chat.is_file():
            chat = None

        cfg = {
            "provider": self._provider,
            "llm_key": self.llm_key.text().strip(),
            "giphy_key": self.giphy_key.text().strip(),
            "model": self.model.currentText().strip(),
            "device": self.device.currentText(),
            "whisper_size": self.whisper.currentText(),
            "cpu_threads": self.cpu_threads.value(),
            "auto_cam": self.auto_cam.isChecked(),
            **{k: sb.value() for k, sb in self.cam.items()},
        }
        keep = {k: v for k, v in cfg.items() if k not in ("llm_key", "giphy_key")}
        keep["remember"] = self.remember.isChecked()
        if self.remember.isChecked():
            self._llm_keys[self._provider] = cfg["llm_key"]
            keep["llm_keys"], keep["giphy_key"] = dict(self._llm_keys), cfg["giphy_key"]
        save_settings(keep)

        self.logs.clear()
        self.bar.setValue(0)
        self.progress_title.setText("Préparation du traitement…")
        self.time_label.setText("Durée écoulée : 00:00   •   Temps restant estimé : —")
        self._started_at = time.monotonic()
        self.elapsed_timer.start()
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        self.thread = QThread()
        self.worker = Worker(video, chat, cfg)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.log.connect(self.logs.appendPlainText)
        self.worker.cam_detected.connect(self._apply_detected_cam)
        self.worker.progress.connect(self._update_progress)
        self.worker.clip_done.connect(self._add_result)
        self.worker.low_potential.connect(self._show_low_potential_warning)
        self.worker.finished.connect(self._finished)
        self.thread.start()

    def _show_low_potential_warning(self, message: str) -> None:
        try:
            QMessageBox.warning(self, APP_NAME, message)
        finally:
            if self.worker:
                self.worker.acknowledge_low_potential()

    def _cancel(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.logs.appendPlainText("Annulation demandée (après l'étape en cours)…")

    def _finished(self, ok: bool, msg: str) -> None:
        self.logs.appendPlainText(msg)
        if ok:
            self.bar.setValue(100)
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        self.elapsed_timer.stop()
        self._update_elapsed()
        if not ok and not msg.startswith("Traitement annulé"):
            QMessageBox.critical(self, APP_NAME, msg)

    def closeEvent(self, event) -> None:
        if self.worker:
            self.worker.cancel()
        if self.thread and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait(3000)
        if self.update_thread and self.update_thread.isRunning():
            self.update_thread.quit()
            self.update_thread.wait(6000)
        event.accept()


def main() -> None:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

