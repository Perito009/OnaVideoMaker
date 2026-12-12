"""Interface Windows native (PySide6) pour OnaVideoMaker."""
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

import requests
from PySide6.QtCore import QObject, QPointF, QRectF, QThread, QTimer, QUrl, Signal, Qt
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QFileDialog, QFormLayout, QGroupBox,
    QHBoxLayout, QLabel, QLineEdit, QListWidget, QMainWindow, QMessageBox,
    QPlainTextEdit, QProgressBar, QPushButton, QSpinBox, QDoubleSpinBox, QVBoxLayout, QWidget,
    QScrollArea, QDialog, QFrame, QListWidgetItem, QSlider,
)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
except ModuleNotFoundError as exc:
    if exc.name != "PySide6.QtMultimedia":
        raise
    QAudioOutput = QMediaPlayer = QVideoSink = None

# Doit rester AVANT l'import du pipeline : en mode fenêtré sys.stdout peut être None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

import main as pipeline  # noqa: E402
import lol_events  # noqa: E402
from llm_providers import PROVIDERS, RETIRED_MODELS, chat_completion, create_client  # noqa: E402

APP_NAME = "OnaVideoMaker"
MAX_CLIP_COUNT = 20
APP_VERSION = "1.5.0"
LOW_VIRAL_SCORE_THRESHOLD = 7.0
LATEST_RELEASE_API = "https://api.github.com/repos/Perito009/OnaVideoMaker/releases/latest"
LATEST_INSTALLER_URL = "https://github.com/Perito009/OnaVideoMaker/releases/latest/download/OnaVideoMaker-Setup.exe"
SETTINGS_FILE = Path(os.getenv("APPDATA", Path.home())) / APP_NAME / "settings.json"
LOG_FILE = SETTINGS_FILE.with_name("last_run.log")
TUTORIAL_VIDEO = pipeline.RESOURCE_DIR / "docs" / "video" / "OnaVideoMaker-Tutoriel-FR.mp4"
# Le worker émet 40 % une fois les moments choisis ; le reste de la barre correspond au rendu des clips
RENDER_START_PERCENT = 40
MEME_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".mov", ".mkv", ".webm"}
MUSIC_EXTENSIONS = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
SFX_EXTENSIONS = MUSIC_EXTENSIONS

# Thème sombre « studio » : fond #0b1020, cartes #131a2e, accent indigo → violet
STYLESHEET = """
    QWidget { color: #e8ecf7; font-size: 13px; font-family: 'Segoe UI Variable', 'Segoe UI', Arial; }
    QMainWindow, QDialog, QWidget#root { background: #0b1020; }
    QToolTip { background: #1a2340; color: #e8ecf7; border: 1px solid #2f3b63; padding: 6px; }

    QFrame#header { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1b2150, stop:1 #2a1b4d);
                    border: 1px solid #323d6b; border-radius: 16px; }
    QFrame#header QLabel { background: transparent; }
    QLabel#logo { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #6366f1, stop:1 #d946ef);
                  color: #ffffff; font-size: 22px; font-weight: 800; border-radius: 12px; }
    QLabel#appTitle { font-size: 20px; font-weight: 700; color: #ffffff; }
    QLabel#appSubtitle { color: #aab4d4; font-size: 12px; }
    QLabel#versionPill { background: #0b1020; color: #a5b4fc; border: 1px solid #3b4780;
                         border-radius: 11px; padding: 3px 12px; font-size: 11px; font-weight: 600; }

    QGroupBox { background: #131a2e; border: 1px solid #26304d; border-radius: 14px;
                margin-top: 10px; font-weight: 600; }
    QGroupBox::title { subcontrol-origin: margin; subcontrol-position: top left; left: 16px;
                       padding: 0 8px; color: #a5b4fc; font-size: 12px; }

    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QListWidget {
        background: #0e1426; border: 1px solid #2a3556; border-radius: 9px; padding: 8px 10px;
        selection-background-color: #6366f1; selection-color: #ffffff; color: #e8ecf7;
    }
    QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover { border: 1px solid #44528a; }
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus, QListWidget:focus {
        border: 1px solid #818cf8; background: #101833;
    }
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { color: #5d6788; background: #0c1122; }
    QComboBox::drop-down { border: 0; background: transparent; width: 28px; }
    QComboBox::down-arrow { image: url({ARROW_DOWN}); width: 12px; height: 12px; }
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { border: 0; background: transparent; width: 22px; }
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow { image: url({ARROW_UP}); width: 10px; height: 10px; }
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow { image: url({ARROW_DOWN}); width: 10px; height: 10px; }
    QComboBox QAbstractItemView { background: #131a2e; color: #e8ecf7; border: 1px solid #2f3b63;
                                  selection-background-color: #4f46e5; outline: 0; }
    QPlainTextEdit#logs { font-family: 'Cascadia Mono', Consolas, monospace; font-size: 12px; color: #c7d2fe; }
    QListWidget { padding: 4px; }
    QListWidget::item { padding: 8px 10px; border-radius: 7px; }
    QListWidget::item:hover { background: #1a2340; }
    QListWidget::item:selected { background: #3730a3; color: #ffffff; }

    QPushButton { background: #1c2547; border: 1px solid #323f6e; border-radius: 9px; padding: 8px 14px;
                  color: #e8ecf7; font-weight: 500; }
    QPushButton:hover { background: #26325f; border: 1px solid #4a5a9c; }
    QPushButton:pressed { background: #151c38; }
    QPushButton:focus { border: 2px solid #22d3ee; padding: 7px 13px; }
    QPushButton:disabled { color: #5d6788; background: #121a30; border: 1px solid #1d2745; }
    QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7);
                          border: 0; padding: 13px 20px; font-size: 14px; font-weight: 700; color: #ffffff; }
    QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7679f5, stop:1 #b66cf9); }
    QPushButton#primary:pressed { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #4f46e5, stop:1 #9333ea); }
    QPushButton#primary:focus { border: 2px solid #22d3ee; padding: 11px 18px; }
    QPushButton#primary:disabled { background: #1c2547; color: #6f7ba3; }
    QPushButton#danger { background: transparent; border: 1px solid #7f2a43; color: #fb7185; }
    QPushButton#danger:hover { background: #3a1626; border: 1px solid #f43f5e; }
    QPushButton#danger:disabled { color: #5d6788; border: 1px solid #1d2745; background: transparent; }

    QProgressBar { background: #0e1426; border: 1px solid #2a3556; border-radius: 9px; min-height: 18px;
                   text-align: center; color: #ffffff; font-size: 11px; font-weight: 600; }
    QProgressBar::chunk { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #22d3ee, stop:0.5 #6366f1, stop:1 #d946ef);
                          border-radius: 8px; }
    QLabel#progressTitle { color: #67e8f9; font-size: 16px; font-weight: 700; }
    QLabel#timeLabel { color: #aab4d4; }
    QLabel#updateStatus, QLabel#videoInfo { color: #8b95b3; font-size: 11px; }

    QCheckBox { spacing: 10px; color: #e8ecf7; }
    QCheckBox::indicator { width: 18px; height: 18px; }
    QCheckBox::indicator:unchecked { background: #0e1426; border: 1px solid #3a4673; border-radius: 5px; }
    QCheckBox::indicator:unchecked:hover { border: 1px solid #818cf8; }
    QCheckBox::indicator:checked { background: #6366f1; border: 1px solid #818cf8; border-radius: 5px;
                                   image: url({CHECK}); }
    QCheckBox:focus { color: #ffffff; }

    QScrollArea#cfgScroll, QWidget#cfgContainer { background: transparent; border: 0; }
    QScrollArea#editorScroll, QWidget#editorContent { background: #0e1426; border: 0; }
    QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
    QScrollBar::handle:vertical { background: #2f3b63; border-radius: 4px; min-height: 28px; }
    QScrollBar::handle:vertical:hover { background: #4a5a9c; }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
    QScrollBar:horizontal { background: transparent; height: 10px; margin: 2px; }
    QScrollBar::handle:horizontal { background: #2f3b63; border-radius: 4px; min-width: 28px; }
    QScrollBar::handle:horizontal:hover { background: #4a5a9c; }
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
"""


def _build_stylesheet() -> str:
    """Génère les petites icônes (chevrons, coche) référencées par la feuille de style."""
    from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
    from PySide6.QtCore import QPointF
    import tempfile

    icon_dir = Path(tempfile.gettempdir()) / f"{APP_NAME}_ui"
    try:
        icon_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        return STYLESHEET.replace("url({ARROW_DOWN})", "none").replace(
            "url({ARROW_UP})", "none").replace("url({CHECK})", "none")

    def draw(name: str, points: list[tuple[float, float]], color: str, width: float) -> str:
        image = QImage(48, 48, QImage.Format_ARGB32)
        image.fill(0)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(color), width)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))
        painter.end()
        path = icon_dir / name
        image.save(str(path))
        return path.as_posix()

    return (
        STYLESHEET
        .replace("{ARROW_DOWN}", draw("arrow_down.png", [(10, 17), (24, 31), (38, 17)], "#a5b4fc", 5))
        .replace("{ARROW_UP}", draw("arrow_up.png", [(10, 31), (24, 17), (38, 31)], "#a5b4fc", 5))
        .replace("{CHECK}", draw("check.png", [(11, 25), (21, 35), (38, 14)], "#ffffff", 6))
    )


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


def _protect(secret: str) -> str:
    """Chiffre un secret avec DPAPI (lié au compte Windows) ; ailleurs, il reste en clair."""
    if not secret or sys.platform != "win32":
        return secret
    import base64
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    raw = secret.encode("utf-8")
    src = Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        return secret
    try:
        return "dpapi:" + base64.b64encode(ctypes.string_at(out.pbData, out.cbData)).decode("ascii")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _unprotect(value: str) -> str:
    """Déchiffre une valeur produite par _protect ; les anciennes valeurs en clair sont conservées."""
    if not isinstance(value, str) or not value.startswith("dpapi:") or sys.platform != "win32":
        return value if isinstance(value, str) else ""
    import base64
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    raw = base64.b64decode(value[6:])
    src = Blob(len(raw), ctypes.cast(ctypes.create_string_buffer(raw, len(raw)), ctypes.POINTER(ctypes.c_char)))
    out = Blob()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        return ""
    try:
        return ctypes.string_at(out.pbData, out.cbData).decode("utf-8")
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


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


def _grab_preview_frame(video_path: Path | None, width: int = 640, height: int = 360) -> QPixmap | None:
    """Image de la vidéo (à ~10 %) pour placer la webcam sur le vrai contenu ; None si illisible."""
    if not video_path or not video_path.is_file():
        return None
    try:
        import av
        from PySide6.QtGui import QImage
        with av.open(str(video_path)) as container:
            stream = container.streams.video[0]
            if container.duration:
                container.seek(int(container.duration * 0.1))
            for frame in container.decode(stream):
                rgb = frame.to_ndarray(format="rgb24")
                rows, cols, _ = rgb.shape
                image = QImage(rgb.data, cols, rows, 3 * cols, QImage.Format_RGB888).copy()
                return QPixmap.fromImage(image).scaled(
                    width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    except Exception:
        return None
    return None


class CameraPreviewCanvas(QLabel):
    camera_moved = Signal(int, int)
    SOURCE_W, SOURCE_H = 1920, 1080

    def __init__(self):
        super().__init__()
        self.camera_region = (1, 1, 0, 0)
        self.drag_origin: QPointF | None = None
        self.drag_position = (0, 0)
        self.setMouseTracking(True)

    def _over_camera(self, pos: QPointF) -> bool:
        w, h, x, y = self.camera_region
        sx, sy = self.width() / self.SOURCE_W, self.height() / self.SOURCE_H
        return x * sx <= pos.x() <= (x + w) * sx and y * sy <= pos.y() <= (y + h) * sy

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._over_camera(event.position()):
            self.drag_origin = event.position()
            self.drag_position = self.camera_region[2:]
            self.setCursor(Qt.ClosedHandCursor)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.drag_origin is not None:
            w, h, _, _ = self.camera_region
            dx = round((event.position().x() - self.drag_origin.x()) * self.SOURCE_W / self.width())
            dy = round((event.position().y() - self.drag_origin.y()) * self.SOURCE_H / self.height())
            x = max(0, min(self.drag_position[0] + dx, self.SOURCE_W - w))
            y = max(0, min(self.drag_position[1] + dy, self.SOURCE_H - h))
            self.camera_moved.emit(x, y)
            event.accept()
            return
        self.setCursor(Qt.OpenHandCursor if self._over_camera(event.position()) else Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self.drag_origin is not None:
            self.drag_origin = None
            self.setCursor(Qt.OpenHandCursor if self._over_camera(event.position()) else Qt.ArrowCursor)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class CameraPreviewDialog(QDialog):
    """Aperçu de la zone webcam (cadre vert) posée sur une image de la vidéo."""

    CANVAS_W, CANVAS_H = 640, 360

    def __init__(self, parent=None, video_path: Path | None = None):
        super().__init__(parent)
        self.video_path = video_path
        self.frame = _grab_preview_frame(video_path, self.CANVAS_W, self.CANVAS_H)
        self.setWindowTitle("Prévisualisation de la position caméra")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        self.canvas = CameraPreviewCanvas()
        self.canvas.setFixedSize(self.CANVAS_W, self.CANVAS_H)
        self.canvas.setStyleSheet("background: #000; border: 1px solid #2a3556; border-radius: 10px;")
        self.canvas.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.canvas.camera_moved.connect(self._move_camera)
        layout.addWidget(self.canvas, 0, Qt.AlignCenter)

        hint = ("Fais glisser le cadre vert pour déplacer la webcam. Pointillés ambre : zone de jeu. Base 1920×1080."
                if self.frame else
                "Fais glisser le cadre vert pour déplacer la webcam. Sélectionne une vidéo pour voir son image.")
        info_label = QLabel(hint)
        info_label.setObjectName("updateStatus")
        info_label.setWordWrap(True)
        layout.addWidget(info_label)

        self.region = {}
        self.game_region = None
        form = QFormLayout()
        for key, label, maximum in (("cam_w", "Largeur", 1920), ("cam_h", "Hauteur", 1080),
                                     ("cam_x", "Position X", 1920), ("cam_y", "Position Y", 1080)):
            spin = QSpinBox()
            spin.setRange(1 if key in ("cam_w", "cam_h") else 0, maximum)
            spin.valueChanged.connect(self._region_changed)
            self.region[key] = spin
            form.addRow(label, spin)
        layout.addLayout(form)

        buttons = QHBoxLayout()
        cancel_btn = QPushButton("Annuler")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(cancel_btn)
        ok_btn = QPushButton("Enregistrer")
        ok_btn.clicked.connect(self.accept)
        buttons.addWidget(ok_btn)
        layout.addLayout(buttons)

    def _region_changed(self) -> None:
        values = tuple(self.region[key].value() for key in ("cam_w", "cam_h", "cam_x", "cam_y"))
        self.update_preview(*values, game=self.game_region)

    def _move_camera(self, x: int, y: int) -> None:
        self.update_preview(self.region["cam_w"].value(), self.region["cam_h"].value(),
                            x, y, game=self.game_region)

    def update_preview(self, cam_w: int, cam_h: int, cam_x: int, cam_y: int,
                       game: tuple[int, int, int, int] | None = None):
        """Dessine la zone webcam (vert) et la zone de jeu (ambre) sur l'image de la vidéo."""
        from PySide6.QtGui import QColor, QPainter, QPen

        self.game_region = game
        for key, value in zip(("cam_w", "cam_h", "cam_x", "cam_y"), (cam_w, cam_h, cam_x, cam_y)):
            spin = self.region[key]
            blocked = spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(blocked)
        self.canvas.camera_region = (cam_w, cam_h, cam_x, cam_y)
        pixmap = self.frame.copy() if self.frame else QPixmap(self.CANVAS_W, self.CANVAS_H)
        if not self.frame:
            pixmap.fill(QColor("#0e1426"))

        scale_x, scale_y = self.CANVAS_W / 1920, self.CANVAS_H / 1080
        painter = QPainter(pixmap)
        if game:
            gw, gh, gx, gy = game
            painter.setPen(QPen(QColor("#fbbf24"), 2, Qt.DashLine))
            painter.drawRect(int(gx * scale_x), int(gy * scale_y), int(gw * scale_x), int(gh * scale_y))
        x, y = int(cam_x * scale_x), int(cam_y * scale_y)
        w, h = int(cam_w * scale_x), int(cam_h * scale_y)
        painter.fillRect(x, y, w, h, QColor(34, 211, 238, 70))
        painter.setPen(QPen(QColor("#34d399"), 2))
        painter.drawRect(x, y, w, h)
        painter.end()

        self.canvas.setPixmap(pixmap)


def _media_files(directory: Path, extensions: set[str]) -> list[str]:
    return sorted(
        (file.name for file in directory.iterdir()
         if file.is_file() and not file.name.startswith(".") and file.suffix.lower() in extensions),
        key=str.casefold,
    )


def _import_media(parent: QWidget, directory: Path, extensions: set[str], title: str) -> list[str]:
    filters = " ".join(f"*{ext}" for ext in sorted(extensions))
    paths, _ = QFileDialog.getOpenFileNames(parent, title, str(Path.home()), f"Fichiers compatibles ({filters})")
    imported = []
    errors = []
    for path in paths:
        source = Path(path)
        if not source.is_file() or source.suffix.lower() not in extensions:
            errors.append(f"{source.name} : fichier introuvable ou format non pris en charge.")
            continue
        try:
            target = directory / source.name
            if source.resolve() == target.resolve():
                imported.append(target.name)
                continue
            index = 2
            while target.exists():
                target = directory / f"{source.stem} ({index}){source.suffix}"
                index += 1
            shutil.copy2(source, target)
            imported.append(target.name)
        except OSError as exc:
            errors.append(f"{source.name} : {exc}")
    if errors:
        QMessageBox.warning(parent, APP_NAME, "Certains fichiers n'ont pas pu être ajoutés :\n" + "\n".join(errors))
    return imported


class MemeLibraryDialog(QDialog):
    def __init__(self, selected: list[str] | None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Choisir mes mèmes")
        self.resize(540, 450)
        layout = QVBoxLayout(self)
        help_label = QLabel(
            "Ajoute tes images ou vidéos, puis coche celles que l'IA peut utiliser. "
            "Elle choisit seulement si un mème convient au moment. Les recherches en ligne restent possibles."
        )
        help_label.setWordWrap(True)
        layout.addWidget(help_label)
        self.list = QListWidget()
        self.list.setAccessibleName("Mèmes autorisés pour le montage")
        layout.addWidget(self.list)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        row = QHBoxLayout()
        add = QPushButton("Ajouter des mèmes…")
        add.clicked.connect(self._add)
        show = QPushButton("Ouvrir le mème sélectionné")
        show.clicked.connect(self._open_selected)
        row.addWidget(add)
        row.addWidget(show)
        layout.addLayout(row)
        buttons = QHBoxLayout()
        cancel = QPushButton("Annuler")
        cancel.clicked.connect(self.reject)
        confirm = QPushButton("Utiliser cette sélection")
        confirm.clicked.connect(self.accept)
        buttons.addWidget(cancel)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)
        self.list.itemChanged.connect(self._update_status)
        for name in _media_files(pipeline.MEMES_DIR, MEME_EXTENSIONS):
            self._add_item(name, selected is None or name in selected)
        self._update_status()

    def _add_item(self, name: str, checked: bool) -> None:
        item = QListWidgetItem(name)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
        item.setCheckState(Qt.Checked if checked else Qt.Unchecked)
        self.list.addItem(item)

    def _add(self) -> None:
        names = _import_media(self, pipeline.MEMES_DIR, MEME_EXTENSIONS, "Ajouter des mèmes")
        existing = {self.list.item(i).text(): self.list.item(i) for i in range(self.list.count())}
        for name in names:
            if name in existing:
                existing[name].setCheckState(Qt.Checked)
            else:
                self._add_item(name, True)
        self._update_status()

    def _open_selected(self) -> None:
        item = self.list.currentItem()
        if item is None:
            QMessageBox.information(self, APP_NAME, "Sélectionne d'abord un mème dans la liste.")
            return
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(pipeline.MEMES_DIR / item.text()))):
            QMessageBox.warning(self, APP_NAME, "Impossible d'ouvrir ce mème avec les applications de ce PC.")

    def _update_status(self) -> None:
        count = len(self.selected_names())
        self.status.setText(f"{count} mème(s) autorisé(s)." if self.list.count()
                            else "Aucun mème ajouté. Tu peux en ajouter ou laisser l'IA chercher en ligne.")

    def selected_names(self) -> list[str]:
        return [self.list.item(i).text() for i in range(self.list.count())
                if self.list.item(i).checkState() == Qt.Checked]


def _preview_source_time(cuts: list[dict], final_time: float) -> tuple[int, float]:
    offset = 0.0
    for index, cut in enumerate(cuts):
        length = float(cut["end"]) - float(cut["start"])
        if final_time < offset + length or index == len(cuts) - 1:
            return index, float(cut["start"]) + max(0.0, min(final_time - offset, length))
        offset += length
    raise ValueError("Aucun segment à prévisualiser.")


class VideoPreviewCanvas(QWidget):
    moved = Signal(object, float, float)
    selected = Signal(object)

    def __init__(self, cfg: dict, parent=None):
        super().__init__(parent)
        self.cfg = cfg
        self.frame = QImage()
        self.images = {}
        self.layers = []
        self.selected_key = None
        self._drag_key = None
        self._drag_offset = None
        self.setMinimumSize(220, 320)
        self.setAccessibleName("Aperçu du clip. Fais glisser le mème pour le déplacer.")

    def set_frame(self, frame) -> None:
        image = frame.toImage()
        if not image.isNull():
            self.frame = image
            self.update()

    def set_layers(self, layers: list[dict], selected_key) -> None:
        for layer in layers:
            name = layer["name"]
            if name in self.images:
                continue
            image = QImage()
            path = pipeline.MEMES_DIR / name
            if name and Path(name).name == name and path.is_file():
                image = QImage(str(path))
                if image.isNull():
                    try:
                        with pipeline.av.open(str(path)) as container:
                            frame = next(container.decode(video=0))
                            rgb = frame.to_ndarray(format="rgb24")
                            image = QImage(rgb.data, frame.width, frame.height,
                                           rgb.strides[0], QImage.Format_RGB888).copy()
                    except (OSError, pipeline.av.error.FFmpegError, StopIteration, IndexError):
                        pass
            self.images[name] = image
        self.layers = layers
        self.selected_key = selected_key
        self.update()

    def _canvas_rect(self) -> QRectF:
        height = min(float(self.height()), float(self.width()) * 1920 / 1080)
        width = height * 1080 / 1920
        return QRectF((self.width() - width) / 2, (self.height() - height) / 2, width, height)

    @staticmethod
    def _draw_cover(painter: QPainter, image: QImage, target: QRectF, source: QRectF) -> None:
        ratio = max(target.width() / source.width(), target.height() / source.height())
        w, h = target.width() / ratio, target.height() / ratio
        cropped = QRectF(source.center().x() - w / 2, source.center().y() - h / 2, w, h)
        painter.drawImage(target, image, cropped)

    def _meme_rect(self, canvas: QRectF, layer: dict) -> QRectF:
        image = self.images[layer["name"]]
        if image.isNull():
            width, height = canvas.width() * 2 / 3, canvas.height() * 0.2
        else:
            scale = min(canvas.width() * 2 / 3 / image.width(),
                        canvas.height() * 540 / 1920 / image.height())
            width, height = image.width() * scale, image.height() * scale
        free_x, free_y = canvas.width() - width, canvas.height() - height
        if layer["position_xy"] is not None:
            x, y = layer["position_xy"]["x"], layer["position_xy"]["y"]
        else:
            preset = layer["preset"]
            margin_x = canvas.width() * 60 / 1080 / free_x if free_x else 0
            margin_y = canvas.height() * 100 / 1920 / free_y if free_y else 0
            x = 0.5 if preset == "center" else (margin_x if preset.endswith("left") else 1 - margin_x)
            y = 0.5 if preset.startswith("center") else (margin_y if preset.startswith("top") else 1 - margin_y)
        return QRectF(canvas.left() + free_x * x, canvas.top() + free_y * y, width, height)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor("#090e1b"))
        canvas = self._canvas_rect()
        painter.fillRect(canvas, QColor("#101833"))
        if not self.frame.isNull():
            image = self.frame
            source = QRectF(0, 0, image.width(), image.height())
            if self.cfg.get("mode") == "gaming":
                def crop(prefix: str, defaults: tuple[int, int, int, int]) -> QRectF:
                    x = max(0, min(int(self.cfg.get(prefix + "_x", defaults[0])), 1904))
                    y = max(0, min(int(self.cfg.get(prefix + "_y", defaults[1])), 1064))
                    w = max(16, min(int(self.cfg.get(prefix + "_w", defaults[2])), 1920 - x))
                    h = max(16, min(int(self.cfg.get(prefix + "_h", defaults[3])), 1080 - y))
                    return QRectF(image.width() * x / 1920, image.height() * y / 1080,
                                  image.width() * w / 1920, image.height() * h / 1080)
                camera = crop("cam", (1320, 800, 330, 280))
                game = crop("game", (0, 0, 1920, 1080)) if self.cfg.get("game_custom") else source
                style = pipeline.enhancements.get_preset(self.cfg.get("enhancement", ""))
                cam_height = canvas.height() * style.get(
                    "facecam_height", pipeline.enhancements.DEFAULT_FACECAM_HEIGHT,
                ) / 1920
                self._draw_cover(painter, image, QRectF(canvas.x(), canvas.y(), canvas.width(), cam_height), camera)
                self._draw_cover(painter, image, QRectF(canvas.x(), canvas.y() + cam_height,
                                                        canvas.width(), canvas.height() - cam_height), game)
            else:
                self._draw_cover(painter, image, canvas, source)
        for layer in self.layers:
            image = self.images[layer["name"]]
            rect = self._meme_rect(canvas, layer)
            if image.isNull():
                painter.fillRect(rect, QColor("#4338ca"))
                painter.setPen(QColor("#ffffff"))
                painter.drawText(rect.adjusted(4, 4, -4, -4), Qt.AlignCenter | Qt.TextWordWrap,
                                 "Aperçu indisponible\n" + layer["name"])
            else:
                painter.drawImage(rect, image)
            if layer["key"] == self.selected_key:
                painter.setPen(QPen(QColor("#22d3ee"), 2, Qt.DashLine))
                painter.drawRect(rect)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            for layer in reversed(self.layers):
                rect = self._meme_rect(self._canvas_rect(), layer)
                if rect.contains(event.position()):
                    self._drag_key = layer["key"]
                    self._drag_offset = event.position() - rect.topLeft()
                    self.selected.emit(self._drag_key)
                    event.accept()
                    return

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_offset is None:
            return
        layer = next((item for item in self.layers if item["key"] == self._drag_key), None)
        if layer is None:
            return
        canvas = self._canvas_rect()
        rect = self._meme_rect(canvas, layer)
        x = (event.position().x() - self._drag_offset.x() - canvas.left()) / (canvas.width() - rect.width())
        y = (event.position().y() - self._drag_offset.y() - canvas.top()) / (canvas.height() - rect.height())
        position = {"x": max(0.0, min(1.0, x)), "y": max(0.0, min(1.0, y))}
        layer["position_xy"] = position
        self.moved.emit(self._drag_key, position["x"], position["y"])
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_offset = None
        self._drag_key = None


class MemeTimeline(QWidget):
    seek = Signal(float)
    selected = Signal(object)
    auto_moved = Signal(int, float)

    def __init__(self, duration: float, cuts: list[dict], parent=None):
        super().__init__(parent)
        self.duration = duration
        self.cuts = cuts
        self.placements = []
        self.auto_items = []
        self.current_time = 0.0
        self.dragging = None
        self.drag_offset = 0.0
        self.resizing = False
        self.setMinimumHeight(78)
        self.setAccessibleName("Timeline : clique pour te déplacer ou glisse un mème.")

    def _x(self, time: float) -> float:
        return 12 + max(0.0, min(self.duration, time)) / max(self.duration, 0.001) * max(1, self.width() - 24)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0e1426"))
        painter.setPen(QColor("#aab4d4"))
        painter.drawText(12, 17, "VIDÉO")
        painter.drawText(12, 48, "MÈMES")
        offset = 0.0
        for cut in self.cuts:
            length = float(cut["end"]) - float(cut["start"])
            painter.fillRect(QRectF(self._x(offset), 20, max(1, self._x(offset + length) - self._x(offset) - 2), 14),
                             QColor("#4f46e5"))
            offset += length
        for placement in self.placements:
            x = self._x(placement.time.value())
            w = max(8, self._x(placement.time.value() + placement.duration.value()) - x)
            painter.fillRect(QRectF(x, 51, w, 18), QColor("#0891b2"))
        for index, start, duration in self.auto_items:
            x = self._x(start)
            w = max(8, self._x(start + duration) - x)
            painter.fillRect(QRectF(x, 51, w, 18), QColor("#a855f7"))
        painter.setPen(QPen(QColor("#ffffff"), 2))
        painter.drawLine(int(self._x(self.current_time)), 0, int(self._x(self.current_time)), self.height())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        t = max(0.0, min(self.duration, (event.position().x() - 12) / max(1, self.width() - 24) * self.duration))
        if 48 <= event.position().y() <= 72:
            for placement in reversed(self.placements):
                if placement.time.value() <= t <= placement.time.value() + placement.duration.value():
                    self.dragging = placement
                    self.drag_offset = t - placement.time.value()
                    self.resizing = abs(event.position().x() - self._x(
                        placement.time.value() + placement.duration.value())) <= 6
                    self.selected.emit(placement)
                    return
            for index, start, duration in reversed(self.auto_items):
                if start <= t <= start + duration:
                    self.dragging = index
                    self.drag_offset = t - start
                    self.selected.emit(index)
                    return
        self.seek.emit(t)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self.dragging is not None:
            t = (event.position().x() - 12) / max(1, self.width() - 24) * self.duration
            if isinstance(self.dragging, int):
                self.auto_moved.emit(self.dragging, max(0.0, t - self.drag_offset))
            elif self.resizing:
                self.dragging.duration.setValue(max(0.3, t - self.dragging.time.value()))
            else:
                self.dragging.time.setValue(max(0.0, t - self.drag_offset))
                self.seek.emit(self.dragging.time.value())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self.dragging = None
        self.resizing = False


class SoundPlacement(QGroupBox):
    """Un son de mème choisi par l'utilisateur, placé sur la timeline du clip final."""

    def __init__(self, total: float, parent=None):
        super().__init__("Son de mème", parent)
        self.total = total
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.sound = QComboBox()
        self.sound.setAccessibleName("Son de mème")
        _fill_sound_combo(self.sound)
        form.addRow("Son", self.sound)
        add = QPushButton("Importer un son…")
        add.clicked.connect(lambda: _import_sound(self, self.sound))
        form.addRow("", add)
        self.time = QDoubleSpinBox()
        self.time.setRange(0, max(0.0, total - 0.3))
        self.time.setDecimals(2)
        self.time.setSingleStep(0.5)
        self.time.setSuffix(" s")
        form.addRow("Moment dans le clip final", self.time)

    def overlay(self, cuts: list[dict]) -> dict | None:
        name = self.sound.currentData()
        if not name:
            return None
        if not (pipeline.SFX_DIR / name).is_file():
            raise ValueError("Choisis un son disponible ou importe-en un.")
        time = min(self.time.value(), max(0.0, self.total - 0.3))
        _, source_time = _preview_source_time(cuts, time)
        return {"time": source_time, "timeline_time": time, "duration": 0.5, "position": "bottom_right",
                "meme_file": "", "sfx_file": name}


def _fill_sound_combo(combo: QComboBox, selected: str = "") -> None:
    combo.clear()
    combo.addItem("Aucun son", "")
    for name in _media_files(pipeline.SFX_DIR, SFX_EXTENSIONS):
        combo.addItem(name, name)
    combo.setCurrentIndex(max(0, combo.findData(selected)))


def _import_sound(parent: QWidget, combo: QComboBox) -> None:
    names = _import_media(parent, pipeline.SFX_DIR, SFX_EXTENSIONS, "Importer un son de mème")
    if names:
        _fill_sound_combo(combo, names[0])


class MemePlacement(QGroupBox):
    def __init__(self, cuts: list[dict], parent=None, *, sfx_enabled: bool = True):
        super().__init__("Mème personnel", parent)
        self.cuts = cuts
        self.position_xy = None
        form = QFormLayout(self)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.meme = QComboBox()
        self.meme.setAccessibleName("Mème à afficher")
        self._refresh_memes()
        form.addRow("Mème", self.meme)
        add = QPushButton("Importer un mème…")
        add.clicked.connect(self._import)
        form.addRow("", add)
        self.sound = None
        if sfx_enabled:
            self.sound = QComboBox()
            self.sound.setAccessibleName("Son du mème")
            _fill_sound_combo(self.sound)
            form.addRow("Son du mème", self.sound)
            add_sound = QPushButton("Importer un son…")
            add_sound.clicked.connect(lambda: _import_sound(self, self.sound))
            form.addRow("", add_sound)
        self.time = QDoubleSpinBox()
        self.time.setRange(0, sum(float(c["end"]) - float(c["start"]) for c in cuts))
        self.time.setDecimals(2)
        self.time.setSingleStep(0.5)
        self.time.setSuffix(" s")
        form.addRow("Début dans le clip final", self.time)
        self.duration = QDoubleSpinBox()
        self.duration.setRange(0.3, 60)
        self.duration.setDecimals(2)
        self.duration.setSingleStep(0.5)
        self.duration.setSuffix(" s")
        first_length = float(cuts[0]["end"]) - float(cuts[0]["start"]) if cuts else 0
        self.duration.setValue(max(0.3, min(2.0, first_length)))
        form.addRow("Durée", self.duration)
        self.position = QComboBox()
        for label, value in (("En bas à droite", "bottom_right"), ("En bas à gauche", "bottom_left"),
                             ("En haut à droite", "top_right"), ("En haut à gauche", "top_left"),
                             ("Au centre", "center")):
            self.position.addItem(label, value)
        self.position.currentIndexChanged.connect(self._reset_position)
        form.addRow("Position à l'écran", self.position)

    def _reset_position(self) -> None:
        self.position_xy = None

    def _refresh_memes(self, selected: str = "") -> None:
        self.meme.clear()
        self.meme.addItem("Choisir un mème…", "")
        for name in _media_files(pipeline.MEMES_DIR, MEME_EXTENSIONS):
            self.meme.addItem(name, name)
        self.meme.setCurrentIndex(max(0, self.meme.findData(selected)))

    def _import(self) -> None:
        names = _import_media(self, pipeline.MEMES_DIR, MEME_EXTENSIONS, "Importer un mème")
        if names:
            self._refresh_memes(names[0])

    def overlay(self) -> dict:
        name = self.meme.currentData()
        if not name or not (pipeline.MEMES_DIR / name).is_file():
            raise ValueError("Choisis un mème disponible ou importe-en un.")
        time, duration = self.time.value(), self.duration.value()
        total = sum(float(cut["end"]) - float(cut["start"]) for cut in self.cuts)
        if time >= total:
            raise ValueError("Choisis un début avant la fin du clip.")
        if time + duration > total + 0.001:
            raise ValueError("Le mème dépasse la fin du clip. Réduis sa durée ou choisis un autre moment.")
        _, source_time = _preview_source_time(self.cuts, time)
        result = {"time": source_time, "timeline_time": time, "duration": duration,
                  "position": self.position.currentData(), "meme_file": name,
                  "sfx_file": self.sound.currentData() or "" if self.sound else ""}
        if self.position_xy is not None:
            result["position_xy"] = dict(self.position_xy)
        return result


class PlanPreviewDialog(QDialog):
    def __init__(self, title: str, plan: dict, transcript: str, parent=None, *, manual_memes: bool = False,
                 source_video: Path | None = None, clip: dict | None = None, cfg: dict | None = None,
                 sfx_enabled: bool = True):
        super().__init__(parent)
        self.setWindowTitle("Studio de montage — vérifier le clip")
        self.resize(1100, 780)
        self.sfx_enabled = sfx_enabled
        self.sound_placements = []
        self.plan = plan
        self.manual_memes = manual_memes
        self.cuts = plan.get("cuts_to_keep", [])
        self.duration = sum(float(c["end"]) - float(c["start"]) for c in self.cuts)
        self.clip_start = float((clip or {}).get("start_time", 0))
        self.cut_index = 0
        self.playhead = 0.0
        self.selected_placement = None
        self.auto_positions = {}
        self.auto_times = {}
        self.auto_durations = {}
        self.auto_index = None
        self.player = None
        self.audio = None
        self.video_sink = None
        self.preview_timeout = None
        self._priming = False
        self._media_initialized = False
        self._closed = False
        layout = QVBoxLayout(self)
        heading = QLabel(title)
        heading.setWordWrap(True)
        layout.addWidget(heading)
        main = QHBoxLayout()
        layout.addLayout(main, 1)
        editor = QVBoxLayout()
        main.addLayout(editor, 3)
        self.canvas = VideoPreviewCanvas(cfg or {}, self)
        self.canvas.moved.connect(self._move_meme)
        self.canvas.selected.connect(self._select_from_canvas)
        editor.addWidget(self.canvas, 1)
        playback = QHBoxLayout()
        self.play_button = QPushButton("Lire")
        self.play_button.clicked.connect(self._toggle_playback)
        self.play_button.setEnabled(False)
        playback.addWidget(self.play_button)
        self.time_label = QLabel(f"0.00 / {self.duration:.2f} s")
        playback.addWidget(self.time_label)
        self.scrubber = QSlider(Qt.Horizontal)
        self.scrubber.setRange(0, max(0, int(self.duration * 1000)))
        self.scrubber.setAccessibleName("Position de lecture du clip final")
        self.scrubber.valueChanged.connect(lambda value: self._seek(value / 1000))
        playback.addWidget(self.scrubber, 1)
        editor.addLayout(playback)
        self.timeline = MemeTimeline(self.duration, self.cuts, self)
        self.timeline.seek.connect(self._seek)
        self.timeline.selected.connect(self._select_placement)
        self.timeline.auto_moved.connect(self._move_auto_time)
        editor.addWidget(self.timeline)
        help_label = QLabel(
            "Clique sur la timeline pour naviguer. Glisse un mème sur l'image pour le placer "
            "et sur la piste MÈMES pour changer son moment."
        )
        help_label.setWordWrap(True)
        editor.addWidget(help_label)
        self.preview_status = QLabel(
            "Aperçu du cadrage et du son source. Les zooms, transitions, sous-titres, musiques et bruitages "
            "sont appliqués au rendu final ; les mèmes animés sont montrés en image fixe."
        )
        self.preview_status.setWordWrap(True)
        editor.addWidget(self.preview_status)
        side = QVBoxLayout()
        main.addLayout(side, 2)
        overlays_box = QGroupBox("Mèmes et bruitages")
        overlays_layout = QVBoxLayout(overlays_box)
        self.choices = []
        for overlay in plan.get("overlays", []):
            name = overlay.get("meme_file")
            sound = overlay.get("sfx_file")
            meme_check = QCheckBox(f"{overlay.get('time', 0)} s — Mème : {name}") if name else None
            sfx_check = QCheckBox(f"{overlay.get('time', 0)} s — Son : {sound}") if sound else None
            for check in (meme_check, sfx_check):
                if check:
                    check.setChecked(True)
                    overlays_layout.addWidget(check)
                    check.toggled.connect(self._update_canvas)
            self.choices.append((meme_check, sfx_check))
        self.music_check = None
        if plan.get("music_file"):
            self.music_check = QCheckBox(f"Musique : {plan['music_file']}")
            self.music_check.setChecked(True)
            overlays_layout.addWidget(self.music_check)
        if not self.choices:
            overlays_layout.addWidget(QLabel("Aucun mème ou bruitage prévu."))
        side.addWidget(overlays_box)
        self.placements = []
        self.removed_placements = []
        if sfx_enabled:
            sound_box = QGroupBox("Sons de mèmes")
            sound_layout = QVBoxLayout(sound_box)
            sound_hint = QLabel("Ajoute un son à un moment précis, indépendamment des mèmes.")
            sound_hint.setWordWrap(True)
            sound_layout.addWidget(sound_hint)
            self.sounds_layout = QVBoxLayout()
            sound_layout.addLayout(self.sounds_layout)
            add_sound = QPushButton("Ajouter un son de mème")
            add_sound.clicked.connect(self._add_sound)
            sound_layout.addWidget(add_sound)
            side.addWidget(sound_box)
        if manual_memes:
            manual_box = QGroupBox("Tes mèmes pour ce clip")
            manual_layout = QVBoxLayout(manual_box)
            hint = QLabel(
                "Ajoute un mème, choisis son fichier et déplace-le sur l'aperçu. "
                "Glisse le bord droit de sa barre pour changer sa durée."
            )
            hint.setWordWrap(True)
            manual_layout.addWidget(hint)
            scroll = QScrollArea()
            scroll.setObjectName("editorScroll")
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            content = QWidget()
            content.setObjectName("editorContent")
            self.placements_layout = QVBoxLayout(content)
            self.placements_layout.addStretch()
            scroll.setWidget(content)
            manual_layout.addWidget(scroll, 1)
            add = QPushButton("Ajouter un mème à ce clip")
            add.clicked.connect(self._add_placement)
            manual_layout.addWidget(add)
            side.addWidget(manual_box, 1)
        else:
            side.addStretch(1)
        self._update_canvas()
        if source_video is not None and source_video.is_file() and self.cuts and QMediaPlayer is not None:
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.video_sink = QVideoSink(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.video_sink)
            self.video_sink.videoFrameChanged.connect(self._video_frame)
            self.player.positionChanged.connect(self._player_position)
            self.player.mediaStatusChanged.connect(self._media_status)
            self.player.errorOccurred.connect(self._media_error)
            self.player.setSource(QUrl.fromLocalFile(str(source_video)))
            self.preview_timeout = QTimer(self)
            self.preview_timeout.setSingleShot(True)
            self.preview_timeout.timeout.connect(self._preview_timeout)
            self.preview_timeout.start(10000)
        else:
            if QMediaPlayer is None:
                multimedia_help = (
                    "Réinstalle OnaVideoMaker avec le programme d'installation officiel."
                    if getattr(sys, "frozen", False)
                    else "Installe les dépendances du projet avec pip install -r requirements.txt."
                )
                self.preview_status.setText(
                    "Aperçu vidéo indisponible : le module Qt Multimedia est absent. "
                    + multimedia_help
                )
            else:
                self.preview_status.setText("Aperçu vidéo indisponible : la source ou les segments sont introuvables.")
        buttons = QHBoxLayout()
        cancel = QPushButton("Annuler le montage")
        cancel.clicked.connect(self.reject)
        confirm = QPushButton("Continuer le rendu")
        confirm.clicked.connect(self._confirm)
        buttons.addWidget(cancel)
        buttons.addWidget(confirm)
        layout.addLayout(buttons)

    def _add_sound(self) -> None:
        if self.duration < 0.5:
            QMessageBox.warning(self, APP_NAME, "Le clip est trop court pour ajouter un son.")
            return
        sound = SoundPlacement(self.duration, self)
        sound.time.setValue(min(self.playhead, max(0.0, self.duration - 0.5)))
        remove = QPushButton("Retirer ce son")

        def _remove() -> None:
            self.sound_placements.remove(sound)
            self.sounds_layout.removeWidget(sound)
            sound.hide()

        remove.clicked.connect(_remove)
        sound.layout().addRow("", remove)
        self.sounds_layout.addWidget(sound)
        self.sound_placements.append(sound)

    def _add_placement(self) -> None:
        if self.duration < 0.3:
            QMessageBox.warning(self, APP_NAME, "Le clip est trop court pour ajouter un mème.")
            return
        placement = MemePlacement(self.cuts, self, sfx_enabled=self.sfx_enabled)
        placement.time.setValue(min(self.playhead, max(0.0, self.duration - 0.3)))
        placement.duration.setValue(min(2.0, self.duration - placement.time.value()))
        remove = QPushButton("Retirer ce mème")
        remove.clicked.connect(lambda: self._remove_placement(placement))
        placement.layout().addRow("", remove)
        select = QPushButton("Sélectionner et placer")
        select.clicked.connect(lambda: self._select_placement(placement))
        placement.layout().addRow("", select)
        self.placements_layout.insertWidget(len(self.placements), placement)
        self.placements.append(placement)
        self.timeline.placements = self.placements
        for signal in (placement.duration.valueChanged, placement.position.currentIndexChanged):
            signal.connect(lambda *args, p=placement: self._placement_changed(p))
        placement.meme.currentIndexChanged.connect(lambda value, p=placement: self._meme_changed(p))
        placement.time.valueChanged.connect(lambda value, p=placement: self._placement_time_changed(p))
        self._select_placement(placement)

    def _remove_placement(self, placement: MemePlacement) -> None:
        self.placements.remove(placement)
        self.placements_layout.removeWidget(placement)
        placement.hide()
        self.removed_placements.append(placement)
        if self.selected_placement is placement:
            self.selected_placement = None
        self.timeline.update()
        self._update_canvas()

    def _select_placement(self, placement) -> None:
        if isinstance(placement, int):
            self.selected_placement = None
            self.auto_index = placement
            for index, start, _ in self.timeline.auto_items:
                if index == placement:
                    self._seek(start)
                    break
        else:
            self.selected_placement = placement
            self.auto_index = None
            self._seek(placement.time.value())
        self._update_canvas()

    def _select_from_canvas(self, key) -> None:
        if isinstance(key, int):
            self.auto_index = key
            self.selected_placement = None
        else:
            self.selected_placement = key
            self.auto_index = None
        self._update_canvas()

    def _placement_changed(self, placement: MemePlacement) -> None:
        self.selected_placement = placement
        self.timeline.update()
        self._update_canvas()

    def _meme_changed(self, placement: MemePlacement) -> None:
        self.canvas.images.pop(placement.meme.currentData(), None)
        self._placement_changed(placement)

    def _placement_time_changed(self, placement: MemePlacement) -> None:
        self.selected_placement = placement
        self._seek(placement.time.value())

    def _update_canvas(self, *_args) -> None:
        layers = []
        auto_items = []
        for index, (overlay, (meme_check, _)) in enumerate(zip(self.plan.get("overlays", []), self.choices)):
            if not meme_check or not meme_check.isChecked():
                continue
            start = float(overlay.get("time", 0))
            mapped = pipeline._map_interval_to_cuts(start, start + max(0.3, float(overlay.get("duration", 2))),
                                                    self.cuts)
            if not mapped or not any(float(c["start"]) <= start < float(c["end"]) for c in self.cuts):
                continue
            final_start = self.auto_times.get(index, float(overlay.get("timeline_time", mapped[0][0])))
            duration = self.auto_durations.get(
                index, float(overlay.get("duration", 2)) if "timeline_time" in overlay
                else mapped[0][1] - mapped[0][0])
            auto_items.append((index, final_start, duration))
            if final_start <= self.playhead < final_start + duration:
                layers.append({"key": index, "name": overlay.get("meme_file", ""),
                               "preset": overlay.get("position", "bottom_right"),
                               "position_xy": self.auto_positions.get(index, overlay.get("position_xy"))})
        for placement in self.placements:
            name = placement.meme.currentData() or ""
            if name and placement.time.value() <= self.playhead < placement.time.value() + placement.duration.value():
                layers.append({"key": placement, "name": name, "preset": placement.position.currentData(),
                               "position_xy": placement.position_xy})
        self.timeline.auto_items = auto_items
        self.timeline.update()
        selected = self.selected_placement if self.selected_placement is not None else self.auto_index
        self.canvas.set_layers(layers, selected)

    def _move_meme(self, key, x: float, y: float) -> None:
        if isinstance(key, int):
            self.auto_positions[key] = {"x": x, "y": y}
        else:
            key.position_xy = {"x": x, "y": y}

    def _move_auto_time(self, index: int, time: float) -> None:
        item = next((item for item in self.timeline.auto_items if item[0] == index), None)
        if item is None:
            return
        duration = max(0.3, item[2])
        if duration > self.duration:
            self.preview_status.setText("Ce clip est trop court pour déplacer le mème.")
            return
        self.auto_times[index] = max(0.0, min(time, max(0.0, self.duration - duration)))
        self.auto_durations[index] = duration
        self._seek(self.auto_times[index])

    def _seek(self, seconds: float) -> None:
        if not self.cuts or self.duration <= 0:
            return
        self.playhead = max(0.0, min(seconds, max(0.0, self.duration - 0.001)))
        self.cut_index, source_time = _preview_source_time(self.cuts, self.playhead)
        self._update_playhead()
        if self.player:
            self.player.setPosition(round((self.clip_start + source_time) * 1000))

    def _update_playhead(self) -> None:
        self.time_label.setText(f"{self.playhead:.2f} / {self.duration:.2f} s")
        blocked = self.scrubber.blockSignals(True)
        self.scrubber.setValue(round(self.playhead * 1000))
        self.scrubber.blockSignals(blocked)
        self.timeline.current_time = self.playhead
        self.timeline.update()
        self._update_canvas()

    def _toggle_playback(self) -> None:
        if not self.player:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.play_button.setText("Lire")
        else:
            if self.playhead >= self.duration:
                self._seek(0.0)
            self.player.play()
            self.play_button.setText("Pause")

    def _media_status(self, status) -> None:
        if status == QMediaPlayer.LoadedMedia and not self._media_initialized:
            self._media_initialized = True
            QTimer.singleShot(0, self._prime_player)
        elif status == QMediaPlayer.EndOfMedia:
            self.play_button.setText("Lire")

    def _prime_player(self) -> None:
        if not self._closed and self.player and self.audio:
            self._priming = True
            self.audio.setMuted(True)
            self._seek(self.playhead)
            self.player.play()

    def _video_frame(self, frame) -> None:
        self.canvas.set_frame(frame)
        if self._priming and not self.canvas.frame.isNull():
            self._priming = False
            QTimer.singleShot(0, self._finish_prime)

    def _finish_prime(self) -> None:
        if not self._closed and self.player and self.audio:
            self.player.pause()
            self._seek(0)
            self.audio.setMuted(False)
            self.play_button.setEnabled(True)
            if self.preview_timeout:
                self.preview_timeout.stop()

    def _preview_timeout(self) -> None:
        if not self._closed and not self.play_button.isEnabled() and self.player:
            self._priming = False
            self.player.stop()
            self.preview_status.setText("L'aperçu vidéo ne répond pas. Tu peux annuler ou continuer sans aperçu.")

    def _media_error(self, error, message: str) -> None:
        self.preview_status.setText(f"Lecture de l'aperçu impossible : {message or str(error)}")
        self.play_button.setEnabled(False)

    def _player_position(self, milliseconds: int) -> None:
        if not self.cuts or not self.player:
            return
        cut = self.cuts[self.cut_index]
        source_time = milliseconds / 1000 - self.clip_start
        start, end = float(cut["start"]), float(cut["end"])
        if source_time < start - 0.25:
            return
        if source_time >= end:
            if self.cut_index + 1 < len(self.cuts):
                next_time = sum(float(c["end"]) - float(c["start"]) for c in self.cuts[:self.cut_index + 1])
                self._seek(next_time)
            else:
                self.play_button.setText("Lire")
                self.playhead = self.duration
                self._update_playhead()
                QTimer.singleShot(0, self._pause_final)
            return
        offset = sum(float(c["end"]) - float(c["start"]) for c in self.cuts[:self.cut_index])
        self.playhead = offset + max(0.0, source_time - start)
        self._update_playhead()

    def _pause_final(self) -> None:
        if not self._closed and self.player and self.playhead >= self.duration:
            self.player.pause()

    def _confirm(self) -> None:
        try:
            for placement in self.placements:
                placement.overlay()
            for sound in self.sound_placements:
                sound.overlay(self.cuts)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            return
        self.accept()

    def selected_plan(self) -> dict:
        plan = dict(self.plan)
        plan["overlays"] = []
        moved_memes = []
        for index, (overlay, (meme_check, sfx_check)) in enumerate(zip(self.plan.get("overlays", []), self.choices)):
            selected = dict(overlay)
            if meme_check and not meme_check.isChecked():
                selected["meme_file"] = ""
            if sfx_check and not sfx_check.isChecked():
                selected["sfx_file"] = ""
            if index in self.auto_positions:
                selected["position_xy"] = dict(self.auto_positions[index])
            if index in self.auto_times and meme_check and meme_check.isChecked():
                moved = dict(selected)
                moved["sfx_file"] = ""
                moved["timeline_time"] = self.auto_times[index]
                moved["duration"] = self.auto_durations[index]
                _, moved["time"] = _preview_source_time(self.cuts, moved["timeline_time"])
                moved_memes.append(moved)
                selected["meme_file"] = ""
            plan["overlays"].append(selected)
        if self.music_check and not self.music_check.isChecked():
            plan["music_file"] = ""
        plan["overlays"].extend(moved_memes)
        plan["overlays"].extend(placement.overlay() for placement in self.placements)
        plan["overlays"].extend(item for item in (s.overlay(self.cuts) for s in self.sound_placements) if item)
        return plan

    def done(self, result: int) -> None:
        self._closed = True
        if self.preview_timeout:
            self.preview_timeout.stop()
        if self.player:
            self.player.stop()
        super().done(result)


class Worker(QObject):
    log = Signal(str)
    progress = Signal(int)
    clip_done = Signal(str)
    finished = Signal(bool, str)
    cam_detected = Signal(dict)
    low_potential = Signal(str)
    plan_preview = Signal(str, dict, str)

    def __init__(self, video: Path, chat: Path | None, cfg: dict):
        super().__init__()
        self.video, self.chat, self.cfg = video, chat, cfg
        self._cancel = False
        self._low_potential_ack = threading.Event()
        self._preview_ack = threading.Event()
        self._preview_plan = None
        self._preview_clip = None

    def cancel(self) -> None:
        self._cancel = True
        self._preview_ack.set()

    def submit_preview(self, plan: dict | None) -> None:
        self._preview_plan = plan
        self._preview_ack.set()

    def _review_plan(self, title: str, plan: dict, transcript: str) -> dict:
        self._preview_plan = None
        self._preview_ack.clear()
        self._check()
        self.plan_preview.emit(title, plan, transcript)
        self._preview_ack.wait()
        self._check()
        if self._preview_plan is None:
            raise Cancelled()
        return self._preview_plan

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

    @staticmethod
    def _gameplay_crop(cfg: dict) -> str:
        """Zone de jeu relative à la résolution réelle ; tout l'écran si elle n'est pas personnalisée."""
        if not cfg.get("game_custom"):
            return "iw:ih:0:0"
        x = min(max(int(cfg.get("game_x", 0)), 0), 1920 - 16)
        y = min(max(int(cfg.get("game_y", 0)), 0), 1080 - 16)
        w = min(max(int(cfg.get("game_w", 1920)), 16), 1920 - x)
        h = min(max(int(cfg.get("game_h", 1080)), 16), 1080 - y)
        return f"iw*{w / 1920:.5f}:ih*{h / 1080:.5f}:iw*{x / 1920:.5f}:ih*{y / 1080:.5f}"

    def run(self) -> None:
        old_stdout = sys.stdout
        sys.stdout = _LogStream(self.log.emit)
        try:
            cfg = self.cfg
            llm_client = create_client(cfg["provider"], cfg["llm_key"])
            pipeline.ENHANCEMENT_PRESET = cfg.get("enhancement", "")
            gaming = cfg.get("mode", "gaming") == "gaming"
            continuous_gameplay = not gaming and pipeline.ENHANCEMENT_PRESET == "gaming"
            no_facecam = False
            if gaming and cfg.get("auto_cam"):
                self.log.emit("Détection automatique de la webcam…")
                detected = pipeline.detect_facecam(self.video)
                if detected:
                    cfg.update(detected)
                    self.cam_detected.emit(detected)
                    self.log.emit("Webcam détectée : {cam_w}x{cam_h} en ({cam_x}, {cam_y}).".format(**detected))
                else:
                    no_facecam = True
                    self.log.emit("Webcam non détectée : mise en page gameplay plein cadre, sans zone webcam.")
            # Les réglages sont exprimés sur une base 1920x1080 ; on les rend indépendants de la résolution réelle.
            if gaming:
                pipeline.FACECAM_CROP = (f"iw*{cfg['cam_w'] / 1920:.5f}:ih*{cfg['cam_h'] / 1080:.5f}:"
                                         f"iw*{cfg['cam_x'] / 1920:.5f}:ih*{cfg['cam_y'] / 1080:.5f}")
            pipeline.GAMEPLAY_CROP = self._gameplay_crop(cfg) if gaming else "iw:ih:0:0"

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
            game_events = []
            if gaming and cfg.get("lol_events_path"):
                game_events.extend(lol_events.load_video_events(
                    Path(cfg["lol_events_path"]), cfg["lol_video_start"], video_duration))
                self.log.emit(f"[LoL] {len(game_events)} événement(s) synchronisé(s) avec la vidéo.")
            if gaming and cfg.get("lol_visual"):
                self.log.emit("[LoL] Analyse visuelle expérimentale en cours ; certains kills peuvent être manqués.")
                visual = lol_events.detect_video_events(self.video, self._check)
                game_events.extend(visual)
                self.log.emit(f"[LoL] {len(visual)} annonce(s) visuelle(s) détectée(s).")
            transcript = pipeline.format_transcript_for_agent1(words, peaks)
            if game_events:
                transcript += "\n\n=== ÉVÉNEMENTS DE JEU LOCAUX ===\n" + "\n".join(
                    f"- {event['time']:.1f}s : "
                    + ("annonce visuelle expérimentale" if event["type"] == "kill_visuel" else
                       f"kill, {event['assists']} assistance(s)")
                    for event in sorted(game_events, key=lambda item: item["time"])
                )
                transcript += "\nCes instants indiquent les kills, pas forcément le début du combat."
            agent_options = {"gaming_mode": True} if gaming and "mode" in cfg else {}
            clip_count = max(3, min(MAX_CLIP_COUNT, int(cfg.get("clip_count", 3) or 3)))
            clips = pipeline.run_agent_1(
                transcript,
                llm_client=llm_client, model_name=cfg["model"],
                video_duration=video_duration, min_clips=clip_count, **agent_options,
            )
            found = len(clips)
            if gaming:
                for clip in clips:
                    pipeline.preserve_gaming_action_context(clip, video_duration)
            if game_events:
                clips = lol_events.add_event_clips(clips, game_events, video_duration)
            if gaming and clips:
                self.log.emit("[Gaming] Analyse de l'action pour inclure chaque combat en entier…")
                camera = {key: cfg[key] for key in ("cam_w", "cam_h", "cam_x", "cam_y") if key in cfg}
                for clip in clips:
                    self._check()
                    before = (float(clip["start_time"]), float(clip["end_time"]))
                    if not pipeline.refine_gaming_clip(self.video, clip, words, video_duration,
                                                       camera if len(camera) == 4 and not no_facecam else None):
                        self.log.emit(f"[Gaming] Analyse de l'action impossible pour {clip.get('clip_id')}.")
                    elif before != (clip["start_time"], clip["end_time"]):
                        self.log.emit(
                            f"[Gaming] {clip.get('clip_id')} : {before[0]:.1f}–{before[1]:.1f}s → "
                            f"{clip['start_time']:.1f}–{clip['end_time']:.1f}s")
                clips = pipeline.resolve_clip_overlaps(clips)
            self.progress.emit(40)
            before_fallback = len(clips)
            clips = pipeline.ensure_minimum_clips(clips, words, peaks, video_duration, clip_count)
            if not clips:
                raise ValueError("Impossible de créer un extrait : durée vidéo invalide.")
            if len(clips) < clip_count:
                self.log.emit(
                    f"La vidéo est trop courte pour {clip_count} extraits distincts : {len(clips)} seront créés.")
            if len(clips) > before_fallback:
                self.log.emit(
                    f"Le LLM a proposé {found} extrait(s) : {len(clips) - before_fallback} extrait(s) de secours "
                    f"ajouté(s) pour atteindre {len(clips)}."
                )
            if found == 0:
                self._notify_low_potential(
                    "Le LLM n'a trouvé aucun extrait à fort potentiel. "
                    "Le montage va continuer avec les extraits disponibles."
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
            used_assets = {"memes": set(), "sfx": set(), "history": pipeline.load_asset_usage()}
            for i, clip in enumerate(clips):
                self._check()
                clip_id = clip.get("clip_id", f"clip_{i + 1:02d}")
                title = clip.get("hook_title", clip_id)
                self.log.emit(f"[{i + 1}/{len(clips)}] Préparation du plan de montage : {clip_id} — {title}")
                assets = pipeline.get_available_assets()
                selected_memes = cfg.get("selected_memes")
                if selected_memes is not None:
                    assets["available_memes"] = [
                        name for name in assets["available_memes"] if name in selected_memes
                    ]
                if cfg.get("background_music", False):
                    assets["available_music"] = _media_files(pipeline.MUSIC_DIR, MUSIC_EXTENSIONS)
                    if not assets["available_music"]:
                        raise ValueError("Aucune musique disponible. Ajoute une musique dans l'application.")
                    chosen_music = cfg.get("selected_music", "")
                    if chosen_music and chosen_music not in assets["available_music"]:
                        raise ValueError(f"Musique choisie introuvable : {chosen_music}")
                manual_memes = cfg.get("manual_memes", False) and not cfg.get("disable_memes", False)
                disable_sfx = bool(cfg.get("disable_sfx", False))
                plan = pipeline.run_agent_2(
                    clip, words, assets,
                    used_assets=used_assets,
                    llm_client=llm_client, model_name=cfg["model"],
                    **({"disable_memes": True} if cfg.get("disable_memes", False) or manual_memes else {}),
                    **({"disable_sfx": True} if disable_sfx else {}),
                    **({"continuous_gameplay": True} if continuous_gameplay else {}),
                )
                if selected_memes is not None:
                    for overlay in plan.get("overlays", []):
                        if overlay.get("meme_file") and overlay["meme_file"] not in assets["available_memes"]:
                            self.log.emit(f"Mème non autorisé ignoré : {overlay['meme_file']}")
                            overlay["meme_file"] = ""
                if cfg.get("background_music", False) and cfg.get("selected_music"):
                    plan["music_file"] = cfg["selected_music"]
                if gaming and (clip.get("action_start_time") is not None or clip.get("protected_game_event")):
                    plan["cuts_to_keep"] = [{"start": 0.0, "end": float(clip["end_time"]) - float(clip["start_time"])}]
                    plan["crossfades"] = []
                elif gaming and clip.get("action_intervals"):
                    clip_duration = float(clip["end_time"]) - float(clip["start_time"])
                    cuts = pipeline.keep_action_in_cuts(
                        plan.get("cuts_to_keep") or [{"start": 0.0, "end": clip_duration}],
                        clip["action_intervals"], float(clip["start_time"]), clip_duration)
                    if cuts != plan.get("cuts_to_keep"):
                        plan["cuts_to_keep"] = cuts
                        plan["crossfades"] = []
                removed = pipeline.prune_invisible_overlays(plan, float(clip["end_time"]) - float(clip["start_time"]))
                if removed:
                    self.log.emit(f"{removed} mème(s) invisible(s) au rendu retiré(s) du plan.")
                if manual_memes:
                    self._preview_clip = dict(clip)
                    cuts = plan.get("cuts_to_keep")
                    pipeline.validate_cut_times(cuts, float(clip["end_time"]) - float(clip["start_time"]))
                    lines = []
                    for word in words:
                        intervals = pipeline._map_interval_to_cuts(
                            float(word["start"]) - float(clip["start_time"]),
                            float(word["end"]) - float(clip["start_time"]), cuts)
                        lines.extend(f"{start:.2f} s — {word['word'].strip()}" for start, _ in intervals)
                    plan = self._review_plan(title, plan, "\n".join(lines))
                (pipeline.WORK_DIR / f"{clip_id}_plan.json").write_text(
                    json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
                safe = "".join(c if c.isalnum() or c in "_-" else "_" for c in title)[:40]
                out = pipeline.OUTPUT_DIR / f"{self.video.stem}_{clip_id}_{safe}.mp4"
                self.log.emit(f"[{i + 1}/{len(clips)}] Rendu vidéo FFmpeg en cours…")
                if gaming and not no_facecam:
                    camera = {key: cfg[key] for key in ("cam_w", "cam_h", "cam_x", "cam_y")}
                    pipeline.render_clip_with_ffmpeg(self.video, clip, plan, words, out, camera)
                elif no_facecam:
                    pipeline.render_clip_with_ffmpeg(self.video, clip, plan, words, out, gameplay_layout=True)
                else:
                    pipeline.render_clip_with_ffmpeg(self.video, clip, plan, words, out, mode="normal")
                pipeline.record_asset_usage(plan)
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


class LiveEventWorker(QObject):
    progress = Signal(float, int)
    finished = Signal(bool, str)

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.stop_event = threading.Event()

    def stop(self):
        self.stop_event.set()

    def run(self):
        try:
            lol_events.monitor_live_events(self.path, self.stop_event, self.progress.emit)
            self.finished.emit(True, "Suivi LoL arrêté ; événements enregistrés.")
        except (requests.RequestException, OSError, ValueError, KeyError, TypeError) as exc:
            self.finished.emit(False, f"Suivi LoL interrompu : {exc}")


class TutorialCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.frame = QImage()
        self.setMinimumSize(640, 360)
        self.setAccessibleName("Vidéo du tutoriel OnaVideoMaker")

    def set_frame(self, frame) -> None:
        image = frame.toImage()
        if not image.isNull():
            self.frame = image
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#05070f"))
        if not self.frame.isNull():
            scaled = self.frame.size().scaled(self.size(), Qt.KeepAspectRatio)
            x = (self.width() - scaled.width()) / 2
            y = (self.height() - scaled.height()) / 2
            painter.drawImage(QRectF(x, y, scaled.width(), scaled.height()), self.frame)
        painter.end()


class TutorialDialog(QDialog):
    def __init__(self, video: Path, show_on_startup: bool, parent=None):
        super().__init__(parent)
        self.video = video
        self.player = self.audio = None
        self.setWindowTitle(f"{APP_NAME} — Tutoriel")
        self.resize(900, 620)
        layout = QVBoxLayout(self)
        title = QLabel("Découvre OnaVideoMaker en 90 secondes")
        title.setObjectName("progressTitle")
        layout.addWidget(title)
        self.canvas = TutorialCanvas()
        layout.addWidget(self.canvas, 1)
        self.status = QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.startup = QCheckBox("Afficher ce tutoriel au démarrage")
        self.startup.setChecked(show_on_startup)
        buttons = QHBoxLayout()
        self.play_button = QPushButton("Pause")
        self.play_button.clicked.connect(self._toggle)
        external = QPushButton("Ouvrir dans le lecteur vidéo")
        external.clicked.connect(self._open_external)
        close = QPushButton("Fermer")
        close.setObjectName("primary")
        close.clicked.connect(self.accept)
        buttons.addWidget(self.startup, 1)
        buttons.addWidget(self.play_button)
        buttons.addWidget(external)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        if not video.is_file():
            self.status.setText("Vidéo du tutoriel introuvable. Réinstalle OnaVideoMaker pour la récupérer.")
            self.play_button.setEnabled(False)
            external.setEnabled(False)
        elif QMediaPlayer is None:
            self.status.setText("Lecture intégrée indisponible : utilise « Ouvrir dans le lecteur vidéo ».")
            self.play_button.setEnabled(False)
        else:
            self.player = QMediaPlayer(self)
            self.audio = QAudioOutput(self)
            self.sink = QVideoSink(self)
            self.player.setAudioOutput(self.audio)
            self.player.setVideoOutput(self.sink)
            self.sink.videoFrameChanged.connect(self.canvas.set_frame)
            self.player.mediaStatusChanged.connect(self._media_status)
            self.player.errorOccurred.connect(self._media_error)
            self.player.setSource(QUrl.fromLocalFile(str(video)))
            self.player.play()

    def _toggle(self) -> None:
        if not self.player:
            return
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
            self.play_button.setText("Lire")
        else:
            self.player.play()
            self.play_button.setText("Pause")

    def _media_status(self, status) -> None:
        if status == QMediaPlayer.EndOfMedia:
            self.play_button.setText("Revoir")
            self.player.setPosition(0)
            self.player.pause()

    def _media_error(self, error, message: str) -> None:
        self.status.setText(f"Lecture impossible ({message or error}). Utilise « Ouvrir dans le lecteur vidéo ».")
        self.play_button.setEnabled(False)

    def _open_external(self) -> None:
        if self.player:
            self.player.pause()
            self.play_button.setText("Lire")
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.video))):
            QMessageBox.warning(self, APP_NAME, "Aucun lecteur vidéo n'a pu ouvrir le tutoriel.")

    def done(self, result: int) -> None:
        if self.player:
            self.player.stop()
        super().done(result)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("OnaVideoMaker — Studio de clipping IA")
        self.resize(1160, 820)
        self.setMinimumSize(980, 640)
        self.settings = load_settings()
        self.thread: QThread | None = None
        self.worker: Worker | None = None
        self.update_thread: QThread | None = None
        self.update_worker: UpdateChecker | None = None
        self.lol_thread: QThread | None = None
        self.lol_worker: LiveEventWorker | None = None

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(18)
        outer.addWidget(self._build_header(self.show_tutorial))
        layout = QHBoxLayout()
        layout.setSpacing(20)
        outer.addLayout(layout, 1)

        # --- Colonne configuration ---
        ai_box = QGroupBox("Intelligence artificielle")
        form = self._new_form(ai_box)
        saved_provider = self.settings.get("provider", "OpenAI")
        self._provider = saved_provider if saved_provider in PROVIDERS else "OpenAI"
        self._llm_keys = {name: _unprotect(key) for name, key in self.settings.get("llm_keys", {}).items()}
        if "openai_key" in self.settings and "OpenAI" not in self._llm_keys:
            self._llm_keys["OpenAI"] = _unprotect(self.settings["openai_key"])
        saved_model = self.settings.get("model", PROVIDERS[self._provider]["models"][0])
        if saved_model in RETIRED_MODELS:
            saved_model = PROVIDERS[self._provider]["models"][0]
        self._llm_models = {self._provider: saved_model}
        self.provider = QComboBox()
        self.provider.addItems(list(PROVIDERS))
        self.provider.setCurrentText(self._provider)
        self.llm_key = QLineEdit(self._key_for_provider(self._provider))
        self.llm_key.setEchoMode(QLineEdit.Password)
        self.llm_key.setPlaceholderText("Colle ta clé API ici…")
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
        self.whisper.setCurrentText(self.settings.get("whisper_size", "small"))
        self.cpu_threads = QSpinBox()
        self.cpu_threads.setRange(1, os.cpu_count() or 1)
        self.cpu_threads.setValue(min(int(self.settings.get("cpu_threads", os.cpu_count() or 1)), os.cpu_count() or 1))
        self.cpu_threads.setToolTip("Nombre de cœurs utilisés pour la transcription CPU.")
        form.addRow("Fournisseur LLM", self.provider)
        form.addRow("Clé API LLM *", self.llm_key)
        form.addRow("", self.remember)
        form.addRow("Modèle LLM", self.model)

        stt_box = QGroupBox("Transcription")
        stt_form = self._new_form(stt_box)
        stt_form.addRow("Whisper", self.whisper)
        stt_form.addRow("Matériel", self.device)
        stt_form.addRow("Cœurs CPU Whisper", self.cpu_threads)

        mode_box = QGroupBox("Mode de montage")
        mode_form = self._new_form(mode_box)
        self.mode = QComboBox()
        self.mode.addItem("Gaming", "gaming")
        self.mode.addItem("Montage normal (sans webcam)", "normal")
        self.mode.setCurrentIndex(1 if self.settings.get("mode") == "normal" else 0)
        mode_form.addRow("Mode", self.mode)
        self.enhancement = QComboBox()
        self.enhancement.setAccessibleName("Style visuel")
        self.enhancement.addItem("Aucun (rendu standard)", "")
        for key, preset in pipeline.enhancements.QUICK_UPGRADE_PRESETS.items():
            self.enhancement.addItem(preset["desc"], key)
        self.enhancement.setCurrentIndex(max(0, self.enhancement.findData(self.settings.get("enhancement", ""))))
        self.enhancement.setToolTip("Étalonnage, effets et sous-titres animés optionnels appliqués au rendu final.")
        mode_form.addRow("Style visuel", self.enhancement)
        self.clip_count = QSpinBox()
        self.clip_count.setRange(3, MAX_CLIP_COUNT)
        self.clip_count.setValue(max(3, min(MAX_CLIP_COUNT, int(self.settings.get("clip_count", 3) or 3))))
        self.clip_count.setSuffix(" vidéos")
        self.clip_count.setAccessibleName("Nombre de vidéos à créer")
        self.clip_count.setToolTip(
            "Nombre minimal de vidéos que l'IA doit créer à partir de la source. "
            "Plus il est élevé, plus le montage est long.")
        mode_form.addRow("Nombre de vidéos", self.clip_count)
        self.disable_memes = QCheckBox("Sans mèmes")
        self.disable_memes.setChecked(bool(self.settings.get("disable_memes", False)))
        self.disable_memes.setToolTip("Désactive les mèmes locaux et les recherches en ligne, sans désactiver les bruitages.")
        mode_form.addRow("", self.disable_memes)
        self.disable_sfx = QCheckBox("Sans sons de mèmes")
        self.disable_sfx.setChecked(bool(self.settings.get("disable_sfx", False)))
        self.disable_sfx.setToolTip("Aucun bruitage n'est ajouté ; la voix et la musique de fond ne changent pas.")
        mode_form.addRow("", self.disable_sfx)
        self.manual_memes = QCheckBox("Choisir et placer mes mèmes pour chaque clip")
        self.manual_memes.setChecked(bool(self.settings.get("manual_memes", False)))
        self.manual_memes.setToolTip(
            "Avant chaque rendu, choisis tes mèmes, leur moment et leur position. L'IA ne choisit pas de mèmes.")
        self.manual_memes.setEnabled(not self.disable_memes.isChecked())
        self.disable_memes.toggled.connect(lambda disabled: self.manual_memes.setEnabled(not disabled))
        mode_form.addRow("", self.manual_memes)
        self.selected_memes = self.settings.get("selected_memes")
        self.memes_button = QPushButton("Choisir mes mèmes…")
        self.memes_button.clicked.connect(self._choose_memes)
        self.disable_memes.toggled.connect(lambda disabled: self.memes_button.setEnabled(not disabled))
        self.memes_button.setEnabled(not self.disable_memes.isChecked())
        mode_form.addRow("", self.memes_button)
        self.memes_status = QLabel()
        self.memes_status.setWordWrap(True)
        mode_form.addRow("", self.memes_status)
        self._update_memes_status()
        self.background_music = QCheckBox("Ajouter une musique de fond")
        self.background_music.setChecked(bool(self.settings.get("background_music", False)))
        self.background_music.setToolTip(
            "Utilise uniquement des musiques que tu as le droit de diffuser.")
        mode_form.addRow("", self.background_music)
        self.music_choice = QComboBox()
        self.music_choice.setAccessibleName("Choix de la musique")
        self._refresh_music_choices(self.settings.get("selected_music", ""))
        mode_form.addRow("Musique", self.music_choice)
        self.music_add_button = QPushButton("Ajouter mes musiques…")
        self.music_add_button.clicked.connect(self._add_music)
        mode_form.addRow("", self.music_add_button)
        self.music_listen_button = QPushButton("Écouter la musique choisie")
        self.music_listen_button.clicked.connect(self._listen_music)
        mode_form.addRow("", self.music_listen_button)
        music_hint = QLabel("Choisis une piste ou laisse l'IA décider. Utilise une musique autorisée à la diffusion.")
        music_hint.setWordWrap(True)
        mode_form.addRow("", music_hint)
        self.background_music.toggled.connect(self._update_music_controls)
        self.music_choice.currentIndexChanged.connect(self._update_music_controls)
        self.music_choice.currentIndexChanged.connect(self._save_media_settings)
        self._update_music_controls()

        cam_box = QGroupBox("Webcam")
        self.cam_box = cam_box
        form = self._new_form(cam_box)
        self.auto_cam = QCheckBox("Détecter automatiquement la webcam")
        self.auto_cam.setToolTip("Repère le visage dans la vidéo au lancement. Décoche pour régler la zone à la main.")
        self.auto_cam.setChecked(bool(self.settings.get("auto_cam", True)))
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

        game_box = QGroupBox("Zone de jeu")
        self.game_box = game_box
        game_form = self._new_form(game_box)
        self.game_custom = QCheckBox("Cadrer la zone de jeu à la main")
        self.game_custom.setToolTip(
            "Par défaut tout l'écran est utilisé. Active pour ignorer les bandeaux ou décors du stream.")
        self.game_custom.setChecked(bool(self.settings.get("game_custom", False)))
        game_form.addRow("", self.game_custom)
        self.game = {}
        for key, label, default, hi in (("game_w", "Jeu largeur", 1920, 1920), ("game_h", "Jeu hauteur", 1080, 1080),
                                        ("game_x", "Jeu X", 0, 1920), ("game_y", "Jeu Y", 0, 1080)):
            sb = QSpinBox()
            sb.setRange(0, hi)
            sb.setSingleStep(10)
            sb.setValue(int(self.settings.get(key, default)))
            sb.valueChanged.connect(self._on_camera_value_changed)
            self.game[key] = sb
            game_form.addRow(label, sb)
        self.game_custom.toggled.connect(self._on_game_custom_toggled)
        self._on_game_custom_toggled(self.game_custom.isChecked())
        game_form.addRow(btn_camera_preview)

        self.lol_box = QGroupBox("Actions League of Legends")
        lol_form = self._new_form(self.lol_box)
        self.lol_visual = QCheckBox("Détection visuelle expérimentale sur la VOD")
        self.lol_visual.setChecked(bool(self.settings.get("lol_visual", False)))
        self.lol_visual.setToolTip("Analyse locale des annonces de kill en français ou en anglais. "
                                   "Des événements peuvent être manqués ou détectés à tort.")
        lol_form.addRow("", self.lol_visual)
        self.lol_events_edit = FileDropEdit({".json"})
        self.lol_events_edit.setText(self.settings.get("lol_events_path", ""))
        self.lol_events_edit.setPlaceholderText("Événements LoL enregistrés (optionnel)")
        lol_form.addRow("Événements locaux", self.lol_events_edit)
        self.lol_pick = QPushButton("Choisir les événements…")
        self.lol_pick.clicked.connect(self._pick_lol_events)
        lol_form.addRow("", self.lol_pick)
        self.lol_video_start = QSpinBox()
        self.lol_video_start.setRange(0, 86400)
        self.lol_video_start.setValue(int(self.settings.get("lol_video_start", 0)))
        self.lol_video_start.setSuffix(" s")
        self.lol_video_start.setToolTip("Horloge du jeu au début de la vidéo, en secondes "
                                        "(exemple : 3 min 58 = 238).")
        lol_form.addRow("Horloge du jeu au début de la vidéo", self.lol_video_start)
        self.lol_capture_btn = QPushButton("Démarrer le suivi LoL")
        self.lol_capture_btn.clicked.connect(self._toggle_lol_capture)
        lol_form.addRow("", self.lol_capture_btn)
        self.lol_status = QLabel("Suivi arrêté. Lance-le pendant la partie ou le replay.")
        self.lol_status.setWordWrap(True)
        lol_form.addRow("", self.lol_status)
        self.mode.currentIndexChanged.connect(self._on_mode_changed)
        self._on_mode_changed()

        btn_assets = QPushButton("Ouvrir le dossier des mèmes / SFX")
        btn_assets.clicked.connect(lambda: self._open(pipeline.MEMES_DIR.parent))

        cfg_container = QWidget()
        cfg_container.setObjectName("cfgContainer")
        cfg_layout = QVBoxLayout(cfg_container)
        cfg_layout.setContentsMargins(0, 0, 12, 0)
        cfg_layout.setSpacing(16)
        for box in (mode_box, ai_box, stt_box, cam_box, game_box, self.lol_box):
            cfg_layout.addWidget(box)
        cfg_layout.addWidget(btn_assets)
        cfg_layout.addStretch(1)
        cfg_scroll = QScrollArea()
        cfg_scroll.setObjectName("cfgScroll")
        cfg_scroll.setWidget(cfg_container)
        cfg_scroll.setWidgetResizable(True)
        cfg_scroll.setFrameShape(QFrame.NoFrame)
        cfg_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cfg_scroll.setFixedWidth(372)
        cfg_scroll.viewport().setAutoFillBackground(False)

        # --- Colonne principale ---
        right = QVBoxLayout()
        right.setSpacing(16)
        source_box = QGroupBox("Source")
        source = QVBoxLayout(source_box)
        source.setContentsMargins(16, 24, 16, 14)
        source.setSpacing(10)
        self.video_edit = FileDropEdit({".mp4", ".mkv", ".mov", ".webm"})
        self.video_edit.setPlaceholderText("VOD (.mp4, .mkv, .mov, .webm) — glisse-dépose ici…")
        self.video_edit.textChanged.connect(self._on_video_path_changed)
        b_video = QPushButton("Parcourir…")
        b_video.clicked.connect(self._pick_video)
        self.chat_edit = FileDropEdit({".json"})
        self.chat_edit.setPlaceholderText("Chat Twitch .json (optionnel) — glisse-dépose ici…")
        b_chat = QPushButton("Parcourir…")
        b_chat.clicked.connect(self._pick_chat)
        for edit, btn in ((self.video_edit, b_video), (self.chat_edit, b_chat)):
            row = QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(edit)
            row.addWidget(btn)
            source.addLayout(row)
        self.video_info = QLabel("Glisse une vidéo ici ou sélectionne-la pour afficher ses informations.")
        self.video_info.setObjectName("videoInfo")
        self.video_info.setWordWrap(True)
        source.addWidget(self.video_info)
        right.addWidget(source_box)

        row = QHBoxLayout()
        row.setSpacing(10)
        self.start_btn = QPushButton("Lancer les agents IA et monter les clips")
        self.start_btn.setObjectName("primary")
        self.start_btn.setDefault(True)
        self.start_btn.clicked.connect(self._start)
        self.cancel_btn = QPushButton("Annuler")
        self.cancel_btn.setObjectName("danger")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self._cancel)
        row.addWidget(self.start_btn, 1)
        row.addWidget(self.cancel_btn)
        right.addLayout(row)

        progress_box = QGroupBox("Progression")
        progress = QVBoxLayout(progress_box)
        progress.setContentsMargins(16, 24, 16, 14)
        progress.setSpacing(8)
        self.progress_title = QLabel("Prêt pour le montage")
        self.progress_title.setObjectName("progressTitle")
        progress.addWidget(self.progress_title)
        self.update_status = QLabel(f"OnaVideoMaker v{APP_VERSION} — vérification des mises à jour…")
        self.update_status.setObjectName("updateStatus")
        progress.addWidget(self.update_status)
        self.bar = QProgressBar()
        progress.addWidget(self.bar)
        self.time_label = QLabel("Durée : 00:00   •   Temps restant : —")
        self.time_label.setObjectName("timeLabel")
        progress.addWidget(self.time_label)
        self.logs = QPlainTextEdit()
        self.logs.setObjectName("logs")
        self.logs.setReadOnly(True)
        progress.addWidget(self.logs, 1)
        right.addWidget(progress_box, 2)

        results_box = QGroupBox("Clips générés — double-clic pour lire")
        results_layout = QVBoxLayout(results_box)
        results_layout.setContentsMargins(16, 24, 16, 14)
        results_layout.setSpacing(10)
        self.results = QListWidget()
        self.results.itemDoubleClicked.connect(lambda it: self._open(Path(it.data(256))))
        results_layout.addWidget(self.results, 1)
        b_out = QPushButton("Ouvrir le dossier de sortie")
        b_out.clicked.connect(lambda: self._open(pipeline.OUTPUT_DIR))
        results_layout.addWidget(b_out)
        right.addWidget(results_box, 1)

        layout.addWidget(cfg_scroll, 0)
        layout.addLayout(right, 1)
        self.elapsed_timer = QTimer(self)
        self.elapsed_timer.setInterval(1000)
        self.elapsed_timer.timeout.connect(self._update_elapsed)
        self._started_at = 0.0
        self._paused_total = 0.0
        self._pause_since = 0.0
        self._render_started = None
        self._last_progress_at = None
        self._log_reset = True
        for button in self.findChildren(QPushButton):
            button.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(_build_stylesheet())
        self._refresh_results()
        QTimer.singleShot(1200, self._check_for_updates)

    @staticmethod
    def _new_form(box: QGroupBox) -> QFormLayout:
        form = QFormLayout(box)
        form.setContentsMargins(16, 24, 16, 14)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        return form

    @staticmethod
    def _build_header(on_tutorial) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        row = QHBoxLayout(header)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)
        logo = QLabel("O")
        logo.setObjectName("logo")
        logo.setAlignment(Qt.AlignCenter)
        logo.setFixedSize(44, 44)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel(APP_NAME)
        title.setObjectName("appTitle")
        subtitle = QLabel("Studio de clipping IA — transforme tes VODs en clips viraux")
        subtitle.setObjectName("appSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        pill = QLabel(f"v{APP_VERSION}")
        pill.setObjectName("versionPill")
        tutorial = QPushButton("▶ Tutoriel")
        tutorial.setToolTip("Revoir la vidéo qui explique le fonctionnement de l'application")
        tutorial.clicked.connect(on_tutorial)
        row.addWidget(logo)
        row.addLayout(titles, 1)
        row.addWidget(tutorial)
        row.addWidget(pill)
        return header

    def show_tutorial(self) -> None:
        dialog = TutorialDialog(TUTORIAL_VIDEO, not load_settings().get("hide_tutorial", False), self)
        dialog.exec()
        settings = load_settings()
        settings["hide_tutorial"] = not dialog.startup.isChecked()
        try:
            save_settings(settings)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Impossible d'enregistrer la préférence du tutoriel : {exc}")

    def show_tutorial_on_startup(self) -> None:
        if not load_settings().get("hide_tutorial", False):
            self.show_tutorial()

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

    def _on_mode_changed(self) -> None:
        gaming = self.mode.currentData() == "gaming"
        self.cam_box.setVisible(gaming)
        self.game_box.setVisible(gaming)
        self.lol_box.setVisible(gaming)

    def _on_game_custom_toggled(self, checked: bool) -> None:
        for sb in self.game.values():
            sb.setEnabled(checked)
        self._on_camera_value_changed()

    def _apply_detected_cam(self, values: dict) -> None:
        for key, value in values.items():
            self.cam[key].setValue(value)

    def _preview_regions(self) -> tuple[tuple, tuple | None]:
        cam = tuple(self.cam[key].value() for key in ("cam_w", "cam_h", "cam_x", "cam_y"))
        game = (tuple(self.game[key].value() for key in ("game_w", "game_h", "game_x", "game_y"))
                if self.game_custom.isChecked() else None)
        return cam, game

    def _on_camera_value_changed(self) -> None:
        """Met à jour l'aperçu de la caméra en temps réel."""
        dialog = getattr(self, "camera_preview_dialog", None)
        if dialog and dialog.isVisible():
            cam, game = self._preview_regions()
            dialog.update_preview(*cam, game=game)

    def _show_camera_preview(self) -> None:
        """Affiche la fenêtre de prévisualisation de la caméra."""
        text = self.video_edit.text().strip()
        video = Path(text) if text else None
        if not self.camera_preview_dialog or self.camera_preview_dialog.video_path != video:
            self.camera_preview_dialog = CameraPreviewDialog(self, video)

        cam, game = self._preview_regions()
        self.camera_preview_dialog.update_preview(*cam, game=game)
        if self.camera_preview_dialog.exec() == QDialog.Accepted:
            values = {key: spin.value() for key, spin in self.camera_preview_dialog.region.items()}
            if values["cam_x"] + values["cam_w"] > 1920 or values["cam_y"] + values["cam_h"] > 1080:
                QMessageBox.warning(self, APP_NAME, "La zone webcam doit rester dans l'image 1920×1080.")
                return
            self.auto_cam.setChecked(False)
            for key, value in values.items():
                self.cam[key].setValue(value)
            settings = load_settings()
            settings.update(values)
            settings["auto_cam"] = False
            try:
                save_settings(settings)
            except OSError as exc:
                QMessageBox.critical(self, APP_NAME, f"Impossible d'enregistrer la webcam : {exc}")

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

    def _active_elapsed(self) -> float:
        """Temps de travail réel, sans les pauses où l'utilisateur relit ou valide un plan."""
        now = time.monotonic()
        paused = self._paused_total + (now - self._pause_since if self._pause_since else 0.0)
        return max(0.0, now - self._started_at - paused)

    def _pause_clock(self) -> None:
        if not self._pause_since:
            self._pause_since = time.monotonic()

    def _resume_clock(self) -> None:
        if self._pause_since:
            self._paused_total += time.monotonic() - self._pause_since
            self._pause_since = 0.0

    def _estimate_remaining(self, elapsed: float) -> str:
        percent = self.bar.value()
        if percent >= 100:
            return "Finalisation…"
        # Avant le rendu, la durée dépend du matériel et de la vidéo : aucune estimation honnête n'est possible.
        if self._render_started is None or percent <= RENDER_START_PERCENT or self._last_progress_at is None:
            return "estimation après le 1er clip"
        done = (percent - RENDER_START_PERCENT) / (100 - RENDER_START_PERCENT)
        seconds_per_clip_share = (self._last_progress_at - self._render_started) / done
        remaining = seconds_per_clip_share * (1 - done) - (elapsed - self._last_progress_at)
        return self._format_duration(max(0.0, remaining))

    def _update_elapsed(self) -> None:
        if not self._started_at:
            return
        elapsed = self._active_elapsed()
        self.time_label.setText(
            f"Durée écoulée : {self._format_duration(elapsed)}   •   "
            f"Temps restant estimé : {self._estimate_remaining(elapsed)}"
        )

    def _update_progress(self, value: int) -> None:
        self.bar.setValue(value)
        if self._started_at and value >= RENDER_START_PERCENT:
            now = self._active_elapsed()
            if self._render_started is None:
                self._render_started = now
            self._last_progress_at = now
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

    def _update_memes_status(self) -> None:
        if self.selected_memes is None:
            self.memes_status.setText("Tous les mèmes locaux sont autorisés.")
        else:
            self.memes_status.setText(f"{len(self.selected_memes)} mème(s) local(aux) autorisé(s).")

    def _choose_memes(self) -> None:
        dialog = MemeLibraryDialog(self.selected_memes, self)
        if dialog.exec() == QDialog.Accepted:
            self.selected_memes = dialog.selected_names()
            self._update_memes_status()
            self._save_media_settings()

    def _refresh_music_choices(self, selected: str = "") -> None:
        signals_blocked = self.music_choice.blockSignals(True)
        self.music_choice.clear()
        self.music_choice.addItem("Laisser l'IA choisir", "")
        for name in _media_files(pipeline.MUSIC_DIR, MUSIC_EXTENSIONS):
            self.music_choice.addItem(name, name)
        index = self.music_choice.findData(selected)
        if selected and index < 0:
            self.music_choice.addItem(f"Introuvable : {selected}", selected)
            index = self.music_choice.count() - 1
        self.music_choice.setCurrentIndex(max(index, 0))
        self.music_choice.blockSignals(signals_blocked)

    def _update_music_controls(self, *_args) -> None:
        enabled = self.background_music.isChecked()
        self.music_choice.setEnabled(enabled)
        self.music_add_button.setEnabled(enabled)
        self.music_listen_button.setEnabled(enabled and bool(self.music_choice.currentData()))

    def _add_music(self) -> None:
        names = _import_media(self, pipeline.MUSIC_DIR, MUSIC_EXTENSIONS, "Ajouter des musiques")
        if names:
            self._refresh_music_choices(names[0])
            self._update_music_controls()
            self._save_media_settings()

    def _listen_music(self) -> None:
        name = self.music_choice.currentData()
        path = pipeline.MUSIC_DIR / name
        if not path.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            QMessageBox.warning(self, APP_NAME, "Impossible d'ouvrir cette musique. Vérifie qu'elle existe toujours.")

    def _save_media_settings(self, *_args) -> None:
        settings = load_settings()
        settings.update(selected_memes=self.selected_memes, selected_music=self.music_choice.currentData())
        try:
            save_settings(settings)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Impossible d'enregistrer la sélection : {exc}")

    def _pick_video(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Choisir une VOD", str(pipeline.INPUT_DIR),
                                           "Vidéos (*.mp4 *.mkv *.mov *.webm);;Tous (*.*)")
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
        info = f"{video.name}  •  {size_mb:.1f} Mo"
        height = pipeline.get_video_height(video)
        if height < 720:
            info += f"  •  ⚠ source en {height}p : le rendu 1080×1920 sera un peu flou"
        elif height != 1080:
            info += f"  •  {height}p"
        self.video_info.setText(info)
        guess = video.with_suffix(".json")
        if guess.is_file() and not self.chat_edit.text().strip():
            self.chat_edit.setText(str(guess))

    def _pick_chat(self) -> None:
        f, _ = QFileDialog.getOpenFileName(self, "Choisir le chat", str(pipeline.INPUT_DIR), "JSON (*.json)")
        if f:
            self.chat_edit.setText(f)

    def _pick_lol_events(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choisir les événements LoL", str(pipeline.WORK_DIR), "JSON (*.json)")
        if path:
            self.lol_events_edit.setText(path)

    def _toggle_lol_capture(self) -> None:
        if self.lol_thread and self.lol_thread.isRunning():
            self.lol_worker.stop()
            self.lol_capture_btn.setEnabled(False)
            return
        path, _ = QFileDialog.getSaveFileName(self, "Enregistrer les événements LoL",
                                              str(pipeline.WORK_DIR / "lol_events.json"), "JSON (*.json)")
        if not path:
            return
        self.lol_events_edit.setText(path)
        self.lol_thread = QThread(self)
        self.lol_worker = LiveEventWorker(Path(path))
        self.lol_worker.moveToThread(self.lol_thread)
        self.lol_thread.started.connect(self.lol_worker.run)
        self.lol_worker.progress.connect(
            lambda seconds, count: self.lol_status.setText(
                f"Partie : {self._format_duration(seconds)} — {count} kill(s) enregistrés."))
        self.lol_worker.finished.connect(self._lol_capture_finished)
        self.lol_worker.finished.connect(self.lol_thread.quit)
        self.lol_worker.finished.connect(self.lol_worker.deleteLater)
        self.lol_capture_btn.setText("Arrêter le suivi LoL")
        self.lol_status.setText("Connexion à la partie ou au replay…")
        self.lol_thread.start()

    def _lol_capture_finished(self, ok: bool, message: str) -> None:
        self.lol_capture_btn.setEnabled(True)
        self.lol_capture_btn.setText("Démarrer le suivi LoL")
        self.lol_status.setText(message)
        if not ok:
            QMessageBox.warning(self, APP_NAME, message)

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
        if (self.mode.currentData() == "gaming" and self.lol_events_edit.text().strip()
                and not Path(self.lol_events_edit.text().strip()).is_file()):
            QMessageBox.warning(self, APP_NAME, "Le fichier d'événements LoL est introuvable.")
            return
        if self.background_music.isChecked():
            available_music = _media_files(pipeline.MUSIC_DIR, MUSIC_EXTENSIONS)
            if not available_music:
                QMessageBox.warning(self, APP_NAME, "Ajoute une musique ou désactive la musique de fond.")
                return
            if self.music_choice.currentData() and self.music_choice.currentData() not in available_music:
                QMessageBox.warning(self, APP_NAME, "La musique choisie est introuvable. Choisis une autre piste.")
                return

        # Tester la connexion LLM avant de lancer le traitement
        try:
            test_client = create_client(self._provider, self.llm_key.text().strip())
            chat_completion(
                test_client,
                model=self.model.currentText().strip(),
                messages=[{"role": "user", "content": "test"}],
                max_tokens=256,
                timeout=(5, 30),
            )
        except Exception as exc:
            # Un modèle à raisonnement peut épuiser ce petit budget : il a répondu, donc clé et modèle sont valides
            if "output limit was reached" in str(exc):
                pass
            else:
                hint = ("Ce modèle n'est plus disponible : choisis-en un autre dans « Modèle LLM »."
                        if "model_not_found" in str(exc) else
                        "Vérifiez votre clé API et votre connexion réseau.")
                QMessageBox.critical(
                    self, APP_NAME,
                    f"Erreur de connexion {self._provider}:\n{exc}\n\n{hint}"
                )
                return

        chat = Path(self.chat_edit.text().strip()) if self.chat_edit.text().strip() else None
        if chat and not chat.is_file():
            chat = None

        cfg = {
            "mode": self.mode.currentData(),
            "enhancement": self.enhancement.currentData() or "",
            "disable_memes": self.disable_memes.isChecked(),
            "disable_sfx": self.disable_sfx.isChecked(),
            "manual_memes": self.manual_memes.isChecked(),
            "background_music": self.background_music.isChecked(),
            "selected_memes": self.selected_memes,
            "selected_music": self.music_choice.currentData(),
            "lol_events_path": self.lol_events_edit.text().strip() if self.mode.currentData() == "gaming" else "",
            "lol_video_start": self.lol_video_start.value(),
            "lol_visual": self.lol_visual.isChecked(),
            "provider": self._provider,
            "llm_key": self.llm_key.text().strip(),
            "model": self.model.currentText().strip(),
            "device": self.device.currentText(),
            "whisper_size": self.whisper.currentText(),
            "clip_count": self.clip_count.value(),
            "cpu_threads": self.cpu_threads.value(),
            "auto_cam": self.auto_cam.isChecked(),
            "game_custom": self.game_custom.isChecked(),
            **{k: sb.value() for k, sb in self.cam.items()},
            **{k: sb.value() for k, sb in self.game.items()},
        }
        keep = {k: v for k, v in cfg.items() if k != "llm_key"}
        keep["remember"] = self.remember.isChecked()
        keep["hide_tutorial"] = load_settings().get("hide_tutorial", False)
        if self.remember.isChecked():
            self._llm_keys[self._provider] = cfg["llm_key"]
            keep["llm_keys"] = {name: _protect(key) for name, key in self._llm_keys.items()}
        save_settings(keep)

        self.logs.clear()
        self._log_reset = True
        self.bar.setValue(0)
        self.progress_title.setText("Préparation du traitement…")
        self.time_label.setText("Durée écoulée : 00:00   •   Temps restant estimé : —")
        self._started_at = time.monotonic()
        self._paused_total = 0.0
        self._pause_since = 0.0
        self._render_started = None
        self._last_progress_at = None
        self.elapsed_timer.start()
        self.start_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)

        self.thread = QThread()
        self.worker = Worker(video, chat, cfg)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.log.connect(self._append_log)
        self.worker.cam_detected.connect(self._apply_detected_cam)
        self.worker.progress.connect(self._update_progress)
        self.worker.clip_done.connect(self._add_result)
        self.worker.low_potential.connect(self._show_low_potential_warning)
        self.worker.plan_preview.connect(self._show_plan_preview)
        self.worker.finished.connect(self._finished)
        self.thread.start()

    def _append_log(self, text: str) -> None:
        """Affiche la ligne dans l'interface et la conserve dans le journal de la dernière exécution."""
        self.logs.appendPlainText(text)
        try:
            LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
            with LOG_FILE.open("w" if self._log_reset else "a", encoding="utf-8") as handle:
                handle.write(text + "\n")
            self._log_reset = False
        except OSError:
            pass

    def _show_low_potential_warning(self, message: str) -> None:
        self._pause_clock()
        try:
            QMessageBox.warning(self, APP_NAME, message)
        finally:
            self._resume_clock()
            if self.worker:
                self.worker.acknowledge_low_potential()

    def _show_plan_preview(self, title: str, plan: dict, transcript: str) -> None:
        worker = self.worker
        selected = None
        self._pause_clock()
        try:
            manual_memes = bool(worker and worker.cfg.get("manual_memes") and not worker.cfg.get("disable_memes"))
            dialog = PlanPreviewDialog(
                title, plan, transcript, self, manual_memes=manual_memes,
                sfx_enabled=not (worker and worker.cfg.get("disable_sfx")),
                source_video=worker.video if worker else None,
                clip=worker._preview_clip if worker else None, cfg=worker.cfg if worker else None,
            )
            if dialog.exec() == QDialog.Accepted:
                selected = dialog.selected_plan()
        finally:
            self._resume_clock()
            if worker:
                worker.submit_preview(selected)

    def _cancel(self) -> None:
        if self.worker:
            self.worker.cancel()
            self.logs.appendPlainText("Annulation demandée (après l'étape en cours)…")

    def _finished(self, ok: bool, msg: str) -> None:
        self._append_log(msg)
        if ok:
            self.bar.setValue(100)
        self.start_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        if self.thread:
            self.thread.quit()
            self.thread.wait()
        self.elapsed_timer.stop()
        self._update_elapsed()
        if ok:
            QApplication.alert(self)
        elif not msg.startswith("Traitement annulé"):
            QMessageBox.critical(self, APP_NAME, f"{msg}\n\nJournal complet : {LOG_FILE}")

    def closeEvent(self, event) -> None:
        if self.thread and self.thread.isRunning():
            choice = QMessageBox.question(
                self, APP_NAME,
                "Un montage est en cours. Quitter l'annulera : les clips non terminés seront perdus.\n"
                "Quitter quand même ?",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if choice != QMessageBox.Yes:
                event.ignore()
                return
        if self.worker:
            self.worker.cancel()
        if self.thread and self.thread.isRunning():
            self.thread.quit()
            self.thread.wait(3000)
        if self.lol_worker and self.lol_thread and self.lol_thread.isRunning():
            self.lol_worker.stop()
            self.lol_thread.quit()
            self.lol_thread.wait()
        if self.update_thread and self.update_thread.isRunning():
            self.update_thread.quit()
            self.update_thread.wait(6000)
        event.accept()


def _app_icon() -> QIcon:
    """Icône de l'application : le logo « O » en dégradé indigo → fuchsia de l'en-tête."""
    from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter

    pixmap = QPixmap(256, 256)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    gradient = QLinearGradient(0, 0, 256, 256)
    gradient.setColorAt(0, QColor("#6366f1"))
    gradient.setColorAt(1, QColor("#d946ef"))
    painter.setBrush(gradient)
    painter.setPen(Qt.NoPen)
    painter.drawRoundedRect(8, 8, 240, 240, 56, 56)
    painter.setPen(QColor("#ffffff"))
    font = QFont("Segoe UI", 130)
    font.setBold(True)
    painter.setFont(font)
    painter.drawText(pixmap.rect(), Qt.AlignCenter, "O")
    painter.end()
    return QIcon(pixmap)


def main() -> None:
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setWindowIcon(_app_icon())
    win = MainWindow()
    win.show()
    QTimer.singleShot(300, win.show_tutorial_on_startup)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

