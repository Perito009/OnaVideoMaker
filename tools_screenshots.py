"""Génère les captures d'écran de la documentation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

import desktop_app  # noqa: E402

OUT = Path(__file__).parent / "docs" / "img"
OUT.mkdir(parents=True, exist_ok=True)

app = QApplication([])
win = desktop_app.MainWindow()
win.openai_key.clear()
win.giphy_key.clear()
win.video_edit.setText(r"C:\Users\Streamer\Videos\ma_vod.mp4")
win.chat_edit.setText(r"C:\Users\Streamer\Videos\ma_vod.json")
win.show()
app.processEvents()
win.grab().save(str(OUT / "01-accueil.png"))

win.logs.setPlainText(
    "Étape 1/4 : analyse du chat\n[Chat] 12 pic(s) de chat détecté(s)\n"
    "Étape 2/4 : transcription Whisper (peut être long)\n8421 mots horodatés.\n"
    "Étape 3/4 : Agent 1 (sélection des moments)\nÉtape 4/4 : montage de 3 clip(s)\n"
    "Montage de clip_01 : Le clutch impossible\n[OK] Clip exporté : ma_vod_clip_01_Le_clutch_impossible.mp4"
)
win.bar.setValue(65)
win._add_result("ma_vod_clip_01_Le_clutch_impossible.mp4")
app.processEvents()
win.grab().save(str(OUT / "02-traitement.png"))
print("OK")
