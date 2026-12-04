import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from openai import OpenAI
from PySide6.QtWidgets import QApplication

import desktop_app
import llm_providers
import main as pipeline


def test_release_version_is_consistent_across_app_installer_and_build():
    root = Path(__file__).parent.parent
    installer = (root / "installer.iss").read_text(encoding="utf-8-sig")
    build = (root / "build.ps1").read_text(encoding="utf-8-sig")
    version = re.search(r"^AppVersion=(.+)$", installer, re.MULTILINE)
    assert version is not None and version.group(1).strip() == desktop_app.APP_VERSION
    assert f"Building OnaVideoMaker v{desktop_app.APP_VERSION}" in build
    assert desktop_app._is_newer_version(desktop_app.APP_VERSION, "1.0.7")
    assert not desktop_app._is_newer_version("v1.0.7", desktop_app.APP_VERSION)


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qt_app, monkeypatch):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {})
    for config in llm_providers.PROVIDERS.values():
        monkeypatch.delenv(config["env_key"], raising=False)
    win = desktop_app.MainWindow()
    yield win
    win.close()


@pytest.mark.parametrize("provider", list(llm_providers.PROVIDERS))
def test_worker_routes_both_agents_to_selected_provider(provider, tmp_path, monkeypatch):
    requests = []
    clip = {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test"}
    replies = [{"clips": [clip]}, {"cuts_to_keep": [{"start": 0, "end": 1}]}]

    def handle(request):
        requests.append(request)
        body = {
            "id": "test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": json.dumps(replies[len(requests) - 1])}}],
        }
        return httpx.Response(200, json=body)

    def client_factory(**kwargs):
        return OpenAI(**kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle)))

    monkeypatch.setattr(llm_providers, "OpenAI", client_factory)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}
    ])
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {"available_memes": [], "available_sfx": []})
    cfg = {
        "provider": provider, "llm_key": "test-key", "giphy_key": "",
        "model": llm_providers.PROVIDERS[provider]["models"][0], "cam_w": 360,
        "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    }
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, cfg)
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()

    assert finished == [(True, "Terminé !")]
    assert len(requests) == 2
    for request in requests:
        assert str(request.url) == llm_providers.PROVIDERS[provider]["base_url"].rstrip("/") + "/chat/completions"
        if provider == "Mistral AI":
            assert str(request.url) == "https://api.mistral.ai/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer test-key"
        body = json.loads(request.content)
        assert body["model"] == cfg["model"]
        assert body["response_format"] == {"type": "json_object"}
    assert rendered[0][1] == clip
    assert rendered[0][5] == {"cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20}
    assert json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))["cuts_to_keep"]


@pytest.mark.parametrize(
    "agent_clips",
    [
        [],
        [{"clip_id": "clip_01", "start_time": 5, "end_time": 20,
          "hook_title": "Moment discret", "viral_score": 4.0}],
    ],
)
def test_worker_continues_montage_and_warns_for_low_potential(agent_clips, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 1, "end": 2},
        {"word": "fin", "start": 30, "end": 31},
    ])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 42.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: agent_clips)
    events = []

    def create_plan(clip, *args, **kwargs):
        events.append("montage")
        return {"cuts_to_keep": [{"start": 0, "end": clip["end_time"] - clip["start_time"]}]}

    rendered = []
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {
        "available_memes": [], "available_sfx": [],
    })
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    warnings = []
    worker.low_potential.connect(lambda message: (warnings.append(message), events.append("warning")))
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()

    assert finished == [(True, "Terminé !")]
    assert len(rendered) == 1
    assert warnings and events.index("warning") < events.index("montage")
    clip = rendered[0][1]
    assert clip["start_time"] >= 0 and clip["end_time"] <= 42
    if not agent_clips:
        assert clip["hook_title"] == "Extrait de secours"
        assert clip["end_time"] - clip["start_time"] == 35


def test_provider_keys_and_models_do_not_cross(window):
    window.llm_key.setText("openai-key")
    window.model.setCurrentText("custom-openai")
    window.provider.setCurrentText("Groq")
    assert window.llm_key.text() == ""
    assert window.model.currentText() == llm_providers.PROVIDERS["Groq"]["models"][0]
    window.llm_key.setText("groq-key")
    window.model.setCurrentText("custom-groq")
    window.provider.setCurrentText("OpenAI")
    assert window.llm_key.text() == "openai-key"
    assert window.model.currentText() == "custom-openai"
    window.provider.setCurrentText("Groq")
    assert window.llm_key.text() == "groq-key"
    assert window.model.currentText() == "custom-groq"


def test_mistral_selection_loads_environment_key_and_preserves_provider_keys(window, monkeypatch):
    monkeypatch.setenv("MISTRAL_API_KEY", "mistral-key")
    window.llm_key.setText("openai-key")
    window.provider.setCurrentText("Mistral AI")
    assert window.provider.currentText() == "Mistral AI"
    assert window.llm_key.text() == "mistral-key"
    assert window.model.currentText() == "mistral-small-latest"
    window.llm_key.setText("updated-mistral-key")
    window.provider.setCurrentText("OpenAI")
    assert window.llm_key.text() == "openai-key"
    window.provider.setCurrentText("Mistral AI")
    assert window.llm_key.text() == "updated-mistral-key"


@pytest.mark.parametrize("remember", [False, True])
def test_settings_migrate_old_key_and_respect_remember(qt_app, tmp_path, monkeypatch, remember):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {
        "openai_key": "old-key", "model": "gpt-4.1-mini", "remember": True,
    })
    saved = []
    monkeypatch.setattr(desktop_app, "save_settings", lambda data: saved.append(data))
    monkeypatch.setattr(desktop_app, "QThread", MagicMock())
    monkeypatch.setattr(desktop_app, "Worker", MagicMock())
    win = desktop_app.MainWindow()
    assert win.llm_key.text() == "old-key"
    assert win.model.currentText() == "gpt-4.1-mini"
    win.provider.setCurrentText("DeepSeek")
    win.llm_key.setText("deepseek-key")
    win.remember.setChecked(remember)
    video = tmp_path / "video.mp4"
    video.touch()
    win.video_edit.setText(str(video))
    win._start()
    assert saved[0]["provider"] == "DeepSeek"
    assert "openai_key" not in saved[0] and "llm_key" not in saved[0]
    if remember:
        assert saved[0]["llm_keys"] == {"OpenAI": "old-key", "DeepSeek": "deepseek-key"}
        monkeypatch.setattr(desktop_app, "load_settings", lambda: saved[0])
        restored = desktop_app.MainWindow()
        assert restored.provider.currentText() == "DeepSeek"
        assert restored.llm_key.text() == "deepseek-key"
        restored.provider.setCurrentText("OpenAI")
        assert restored.llm_key.text() == "old-key"
        restored.close()
    else:
        assert "llm_keys" not in saved[0] and "giphy_key" not in saved[0]
    win.thread = None
    win.worker = None
    win.close()


def test_rate_limit_is_reported_without_switching_providers(tmp_path, monkeypatch):
    requests = []

    def handle(request):
        requests.append(request)
        return httpx.Response(429, json={"error": {"message": "no credits remaining", "type": "insufficient_quota"}})

    def client_factory(**kwargs):
        return OpenAI(**kwargs, max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle)))

    monkeypatch.setattr(llm_providers, "OpenAI", client_factory)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert len(requests) == 1
    assert requests[0].url.host == "api.groq.com"
    assert finished[0][0] is False and "no credits remaining" in finished[0][1]


def test_rejects_unknown_provider_and_empty_key():
    with pytest.raises(ValueError, match="inconnu"):
        llm_providers.create_client("unknown", "key")
    with pytest.raises(ValueError, match="clé API Groq"):
        llm_providers.create_client("Groq", "  ")


def test_ffmpeg_retries_with_installed_version_when_bundled_dll_is_missing(tmp_path, monkeypatch, capsys):
    bundled = tmp_path / "bin" / "ffmpeg.exe"
    installed = tmp_path / "installed" / "ffmpeg.exe"
    monkeypatch.setattr(pipeline, "_bundled_ffmpeg", bundled)
    monkeypatch.setattr(pipeline, "FFMPEG", str(bundled))
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: str(installed))
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd.copy())
        return subprocess.CompletedProcess(cmd, 0xC0000135 if len(calls) == 1 else 0, stderr=b"")

    monkeypatch.setattr(pipeline.subprocess, "run", run)
    pipeline.run_ffmpeg(["ffmpeg", "-version"])
    pipeline.run_ffmpeg(["ffmpeg", "-version"])
    assert [call[0] for call in calls] == [str(bundled), str(installed), str(installed)]
    assert "bibliothèque manquante" in capsys.readouterr().out


def test_ffmpeg_reports_missing_dll_without_an_alternative(tmp_path, monkeypatch):
    bundled = tmp_path / "bin" / "ffmpeg.exe"
    monkeypatch.setattr(pipeline, "_bundled_ffmpeg", bundled)
    monkeypatch.setattr(pipeline, "FFMPEG", str(bundled))
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: None)
    monkeypatch.setattr(pipeline.subprocess, "run", lambda cmd, **kwargs:
                        subprocess.CompletedProcess(cmd, 0xC0000135, stderr=b""))
    with pytest.raises(RuntimeError, match="bibliothèque nécessaire à FFmpeg"):
        pipeline.run_ffmpeg(["ffmpeg", "-version"])


@pytest.mark.parametrize("clip", [
    {"start_time": 34.1, "end_time": 55},
    {"start_time": -1, "end_time": 10},
    {"start_time": 10, "end_time": 10},
    {"start_time": 0, "end_time": float("nan")},
    {"start_time": 0},
])
def test_rejects_clip_outside_source(clip):
    with pytest.raises(ValueError, match="clip.*durée"):
        pipeline.validate_clip_times(clip, 35)


@pytest.mark.parametrize("cuts", [
    [{"start": 0, "end": 11}],
    [{"start": -1, "end": 5}],
    [{"start": 5, "end": 5}],
    [{"start": 0, "end": float("inf")}],
    [],
])
def test_rejects_invalid_editing_cuts(cuts):
    with pytest.raises(ValueError, match="découpe"):
        pipeline.validate_cut_times(cuts, 10)


def test_worker_reports_ai_clip_outside_source_before_editing(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 35.0)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    requests = []

    def handle(request):
        requests.append(request)
        body = {"id": "test", "object": "chat.completion", "created": 0, "model": "test",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps({"clips": [
                                 {"clip_id": "clip_01", "start_time": 34.1, "end_time": 55}
                             ]})}}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(llm_providers, "OpenAI", lambda **kwargs: OpenAI(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle))))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test-model",
        "cam_w": 360, "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert len(requests) == 1
    assert finished[0][0] is False and "durée" in finished[0][1]
    assert "35" in json.loads(requests[0].content)["messages"][1]["content"]


def test_render_rejects_truncated_video_without_overwriting_output(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "2",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    output = tmp_path / "output.mp4"
    output.write_bytes(b"existing output")
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    real_duration = pipeline.get_video_duration
    monkeypatch.setattr(pipeline, "get_video_duration",
                        lambda path: 35.0 if path == video else real_duration(path))
    monkeypatch.setattr(pipeline, "detect_facecam", lambda path: None)
    with pytest.raises(RuntimeError, match="durée"):
        pipeline.render_clip_with_ffmpeg(video, {"clip_id": "clip_01", "start_time": 1, "end_time": 9},
                                         {"cuts_to_keep": [{"start": 0, "end": 8}]}, [], output)
    assert output.read_bytes() == b"existing output"
    assert not list(tmp_path.glob("tmp*.mp4"))


@pytest.mark.parametrize("target", [None, "facecam", "gameplay"])
@pytest.mark.parametrize("size", ["320x240", "1280x720", "1920x1080"])
@pytest.mark.parametrize("overlay", [False, True])
def test_worker_renders_video_with_mocked_llm(tmp_path, monkeypatch, target, size, overlay):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=440", "-t", "1",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    overlays = []
    if overlay:
        memes, sfx = tmp_path / "memes", tmp_path / "sfx"
        memes.mkdir()
        sfx.mkdir()
        subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=red:size=160x120:rate=5",
                        "-t", "1", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(memes / "m.mp4")],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "sine=frequency=880", "-t", "0.5",
                        str(sfx / "s.wav")], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        monkeypatch.setattr(pipeline, "MEMES_DIR", memes)
        monkeypatch.setattr(pipeline, "SFX_DIR", sfx)
        overlays = [{"time": 0.2, "duration": 0.6, "position": "bottom_right",
                     "meme_file": "m.mp4", "sfx_file": "s.wav"}]
    replies = iter([
        {"clips": [{"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test"}]},
        {"cuts_to_keep": [{"start": 0, "end": 1}],
         "zoom_events": ([{"start": 0, "end": 0.5, "scale": 1.15, "target": target}] if target else []),
         "overlays": overlays},
    ])

    def handle(request):
        body = {"id": "test", "object": "chat.completion", "created": 0, "model": "test",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": json.dumps(next(replies))}}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(llm_providers, "OpenAI", lambda **kwargs: OpenAI(
        **kwargs, http_client=httpx.Client(transport=httpx.MockTransport(handle))))
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}
    ])
    worker = desktop_app.Worker(video, None, {
        "provider": "Groq", "llm_key": "test-key", "giphy_key": "",
        "model": llm_providers.PROVIDERS["Groq"]["models"][0], "cam_w": 360,
                "cam_h": 270, "cam_x": 1540, "cam_y": 20,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished, clips = [], []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.clip_done.connect(clips.append)
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert len(clips) == 1 and os.path.getsize(clips[0]) > 0
    assert pipeline.get_video_duration(Path(clips[0])) == pytest.approx(1.0, abs=0.1)


@pytest.mark.parametrize("corner", ["bas-droite", "haut-gauche"])
def test_detect_facecam_finds_the_face_corner(tmp_path, monkeypatch, corner):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    x, y = (480, 250) if corner == "bas-droite" else (20, 10)
    video = tmp_path / "input.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i",
        f"color=c=0x203040:s=640x360:r=5,drawbox=x={x}:y={y}:w=110:h=100:color=0xD2A58C:t=fill",
        "-t", "6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    cam = pipeline.detect_facecam(video, interval=1)
    assert cam is not None
    face_x, face_y = (x + 55) * 3, (y + 50) * 3
    assert cam["cam_x"] <= face_x <= cam["cam_x"] + cam["cam_w"]
    assert cam["cam_y"] <= face_y <= cam["cam_y"] + cam["cam_h"]


def test_detect_facecam_returns_none_without_a_face(tmp_path, monkeypatch):
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("FFmpeg absent du PATH")
    video = tmp_path / "input.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "color=c=0x203040:s=640x360:r=5", "-t", "6",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    assert pipeline.detect_facecam(video, interval=1) is None
