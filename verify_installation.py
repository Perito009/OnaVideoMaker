#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Script de verification complete de OnaVideoMaker."""
import os
import sys
import json
import shutil
from pathlib import Path

print("=" * 70)
print("VERIFICATION OnaVideoMaker v1.3.0")
print("=" * 70)

# 1. Verifier la version dans le code
print("\n[1] VERIFICATION VERSION")
try:
    import desktop_app
    version = desktop_app.APP_VERSION
    print(f"    OK: APP_VERSION = {version}")
    if version != "1.3.0":
        print(f"    WARNING: Version attendue 1.3.0, trouvee {version}")
except Exception as e:
    print(f"    ERROR: {e}")

# 2. Verifier le cache HuggingFace
print("\n[2] VERIFICATION CACHE HUGGINGFACE")
hf_cache = os.getenv("HF_HOME", str(Path.home() / ".cache" / "huggingface"))
hf_hub = Path(hf_cache) if hf_cache.endswith("hub") else Path(hf_cache) / "hub"
print(f"    Cache path: {hf_hub}")
if hf_hub.exists():
    model_dirs = list(hf_hub.glob("models--Systran--faster-whisper-*"))
    if model_dirs:
        print(f"    Found {len(model_dirs)} Whisper model folder(s):")
        for d in model_dirs:
            size_mb = sum(f.stat().st_size for f in d.rglob("*") if f.is_file()) / (1024 * 1024)
            has_model_bin = any(d.rglob("model.bin"))
            status = "OK" if has_model_bin else "INCOMPLETE"
            print(f"      [{status}] {d.name} ({size_mb:.1f} MB)")
    else:
        print(f"    OK: Aucun modele Whisper en cache (sera telecharge a la premiere utilisation)")
else:
    print(f"    OK: Dossier cache n'existe pas encore")

# 3. Verifier l'espace disque
print("\n[3] VERIFICATION ESPACE DISQUE")
disk_usage = shutil.disk_usage(Path.home())
free_gb = disk_usage.free / (1024 ** 3)
total_gb = disk_usage.total / (1024 ** 3)
print(f"    Espace libre: {free_gb:.1f} GB / {total_gb:.1f} GB")
if free_gb < 3:
    print(f"    WARNING: Moins de 3 GB libres (requis pour telecharger les modeles)")
else:
    print(f"    OK: Espace disque suffisant")

# 4. Verifier les dependances principales
print("\n[4] VERIFICATION DEPENDANCES")
dependencies = {
    "PySide6": "Interface graphique",
    "faster_whisper": "Transcription audio",
    "openai": "API LLM",
    "requests": "Telechargements HTTP",
    "av": "Traitement video",
}
missing = []
for dep, desc in dependencies.items():
    try:
        __import__(dep)
        print(f"    OK  {dep:20s} - {desc}")
    except ImportError:
        print(f"    ERR {dep:20s} - {desc}")
        missing.append(dep)

if missing:
    print(f"\n    WARNING: Dependances manquantes: {', '.join(missing)}")
    print(f"    Solution: python -m pip install -r requirements.txt")

# 5. Verifier les settings utilisateur
print("\n[5] VERIFICATION SETTINGS")
settings_path = Path(os.getenv("APPDATA", Path.home())) / "OnaVideoMaker" / "settings.json"
if settings_path.exists():
    try:
        settings = json.loads(settings_path.read_text())
        print(f"    OK: Settings trouves: {settings_path}")
        whisper_model = settings.get("whisper_size", "medium")
        print(f"       - Modele Whisper configure: {whisper_model}")
    except Exception as e:
        print(f"    WARNING: Erreur lecture settings: {e}")
else:
    print(f"    INFO: Aucun settings existant (sera cree au premier lancement)")

# 6. Conseils pour le test
print("\n" + "=" * 70)
print("RECOMMANDATIONS POUR LE TEST")
print("=" * 70)
print("""
1. Testez d'abord avec le modele 'small' (plus rapide):
   - Dans l'interface: Configuration -> Whisper -> 'small'

2. Assurez-vous que votre connexion Internet est stable
   (minimum 500 MB/s pour telecharger les modeles)

3. Si le probleme persiste:
   a) Fermez l'application
   b) Executez: cleanup_cache.ps1 (PowerShell)
   c) Redémarrez l'application

4. Pour voir les logs de debogage:
   - Les messages Whisper apparaissent dans la zone "Logs" de l'interface
   - Verifiez que "Chemin cache:" et "OK Modele telecharge" s'affichent
""")

print("=" * 70)
print("VERIFICATION TERMINEE")
print("=" * 70)
