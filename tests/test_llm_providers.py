import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import httpx
import pytest
from openai import OpenAI
from PySide6.QtCore import QPoint, QThread, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

import desktop_app
import llm_providers
import main as pipeline


def test_release_version_is_consistent_across_app_installer_and_build():
    root = Path(__file__).parent.parent
    installer = (root / "installer.iss").read_text(encoding="utf-8-sig")
    build = (root / "build.ps1").read_text(encoding="utf-8-sig")
    version_info = (root / "version_info.txt").read_text(encoding="utf-8-sig")
    version = re.search(r"^AppVersion=(.+)$", installer, re.MULTILINE)
    assert version is not None and version.group(1).strip() == desktop_app.APP_VERSION
    assert f"Building OnaVideoMaker v{desktop_app.APP_VERSION}" in build
    for field in ("FileVersion", "ProductVersion"):
        assert f"StringStruct('{field}', '{desktop_app.APP_VERSION}')" in version_info
    version_tuple = tuple(map(int, desktop_app.APP_VERSION.split("."))) + (0,)
    for field in ("filevers", "prodvers"):
        assert re.search(rf"\b{field}=\s*{re.escape(str(version_tuple))}", version_info)
    assert desktop_app._is_newer_version(desktop_app.APP_VERSION, "1.0.7")
    assert not desktop_app._is_newer_version("v1.0.7", desktop_app.APP_VERSION)


def test_build_refuses_to_delete_existing_output(tmp_path):
    powershell = shutil.which("powershell") or shutil.which("pwsh")
    if not powershell:
        pytest.skip("PowerShell unavailable")
    app_dir = tmp_path / "OnaVideoMaker"
    app_dir.mkdir()
    existing = app_dir / "keep.txt"
    existing.write_text("existing output", encoding="utf-8")
    script = Path(__file__).parent.parent / "build.ps1"
    result = subprocess.run(
        [powershell, "-NoProfile", "-NonInteractive", "-File", str(script),
         "-OutputDirectory", str(tmp_path)],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "Build output already exists" in result.stderr
    assert existing.read_text(encoding="utf-8") == "existing output"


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


def test_chat_completion_adapts_to_models_with_restricted_parameters():
    seen = []

    def handle(request):
        body = json.loads(request.content)
        seen.append(body)
        for param, code in (("max_tokens", "unsupported_parameter"), ("temperature", "unsupported_value")):
            if param in body:
                return httpx.Response(400, json={"error": {
                    "message": f"{param} not supported", "type": "invalid_request_error",
                    "param": param, "code": code}})
        return httpx.Response(200, json={
            "id": "test", "object": "chat.completion", "created": 0, "model": "test",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}]})

    client = OpenAI(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    reply = llm_providers.chat_completion(
        client, model="m", messages=[{"role": "user", "content": "x"}], max_tokens=1, temperature=0.5)
    assert reply.choices[0].message.content == "ok"
    assert "max_completion_tokens" in seen[-1] and "max_tokens" not in seen[-1] and "temperature" not in seen[-1]


def test_chat_completion_does_not_hide_other_errors():
    def handle(request):
        return httpx.Response(400, json={"error": {"message": "bad", "type": "invalid_request_error",
                                                   "param": "model", "code": "model_not_found"}})

    client = OpenAI(api_key="k", http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    with pytest.raises(Exception, match="bad"):
        llm_providers.chat_completion(client, model="m", messages=[], max_tokens=1)


def test_start_accepts_reasoning_model_that_exhausts_the_probe_budget(window, tmp_path, monkeypatch):
    client = MagicMock()
    client.chat.completions.create.side_effect = Exception(
        "Could not finish the message because max_tokens or model output limit was reached.")
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: client)
    monkeypatch.setattr(desktop_app, "save_settings", lambda data: None)
    monkeypatch.setattr(desktop_app, "QThread", MagicMock())
    worker_class = MagicMock()
    monkeypatch.setattr(desktop_app, "Worker", worker_class)
    critical = MagicMock()
    monkeypatch.setattr(desktop_app.QMessageBox, "critical", critical)
    video = tmp_path / "video.mp4"
    video.touch()
    window.video_edit.setText(str(video))
    window.llm_key.setText("key")
    window._start()
    critical.assert_not_called()
    worker_class.assert_called_once()
    window.thread = None
    window.worker = None


def _fake_llm(plan):
    client = MagicMock()
    client.chat.completions.create.return_value.choices = [
        MagicMock(message=MagicMock(content=json.dumps(plan)))]
    return client


def test_repeated_meme_search_keeps_llm_choice_instead_of_random_replacement():
    plan = {"overlays": [{"time": 1, "duration": 2, "meme_file": "",
                          "search_meme_query": "confused travolta", "sfx_file": "", "position": "bottom_right"}]}
    clip = {"start_time": 0, "end_time": 10}
    used = {"memes": set(), "sfx": set(), "queries": set()}

    first = pipeline.run_agent_2(clip, [], {"available_memes": [], "available_sfx": []},
                                 used_assets=used, llm_client=_fake_llm(json.loads(json.dumps(plan))))
    assert first["overlays"][0]["search_meme_query"] == "confused travolta"

    second = pipeline.run_agent_2(clip, [], {"available_memes": [], "available_sfx": []},
                                  used_assets=used, llm_client=_fake_llm(json.loads(json.dumps(plan))))
    assert second["overlays"][0]["search_meme_query"] == "confused travolta"

    third = pipeline.run_agent_2(clip, [], {"available_memes": ["local.mp4"], "available_sfx": []},
                                 used_assets=used, llm_client=_fake_llm(json.loads(json.dumps(plan))))
    assert third["overlays"][0]["meme_file"] == ""
    assert third["overlays"][0]["search_meme_query"] == "confused travolta"


def test_cut_ending_on_clip_end_survives_float_rounding():
    clip_duration = 71.58 - 33.68
    assert pipeline.validate_cut_times([{"start": 30.68, "end": 37.9}], clip_duration) > 0
    with pytest.raises(ValueError):
        pipeline.validate_cut_times([{"start": 30.68, "end": 38.5}], clip_duration)


def test_giphy_download_uses_the_mp4_file_not_the_page_url(tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MEMES_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "GIPHY_API_KEY", "key")
    urls = []

    def fake_get(url, **kwargs):
        urls.append(url)
        response = MagicMock()
        response.json.return_value = {"data": [{
            "url": "https://giphy.com/gifs/page",
            "images": {"original_mp4": {"mp4": "https://media.giphy.com/clip.mp4"}},
        }]}
        response.content = b"video"
        return response

    monkeypatch.setattr(pipeline.requests, "get", fake_get)
    assert pipeline.fetch_meme_from_web("shocked cat") == "web_shocked_cat.mp4"
    assert urls[-1] == "https://media.giphy.com/clip.mp4"


def test_repeated_assets_remain_available_and_are_not_replaced_at_random():
    plan = {"clip_tone": "serious", "overlays": [
        {"time": 1, "duration": 2, "meme_file": "sad_reaction.mp4", "search_meme_query": "",
         "sfx_file": "dramatic.mp3", "position": "bottom_right"}]}
    used = {"memes": {"sad_reaction.mp4"}, "sfx": {"dramatic.mp3"}, "queries": set()}
    client = _fake_llm(plan)
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10}, [],
        {"available_memes": ["sad_reaction.mp4", "funny_reaction.mp4"],
         "available_sfx": ["dramatic.mp3", "funny_laugh.mp3"]},
        used_assets=used, llm_client=client,
    )
    assert result["overlays"][0]["meme_file"] == "sad_reaction.mp4"
    assert result["overlays"][0]["sfx_file"] == "dramatic.mp3"
    payload = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert set(payload["assets"]["available_memes"]) == {"sad_reaction.mp4", "funny_reaction.mp4"}
    assert set(payload["assets"]["available_sfx"]) == {"dramatic.mp3", "funny_laugh.mp3"}
    assert payload["used_assets"] == {"memes": ["sad_reaction.mp4"], "sfx": ["dramatic.mp3"]}


def test_serious_clip_drops_humorous_sfx_and_provides_context_to_llm():
    client = _fake_llm({
        "clip_tone": "serious",
        "overlays": [
            {"time": 1, "duration": 2, "meme_file": "funny_reaction.mp4", "search_meme_query": "",
             "sfx_file": "A_raucous_crowd_laughing.mp3", "position": "bottom_right"},
            {"time": 4, "duration": 2, "meme_file": "", "search_meme_query": "",
             "sfx_file": "cinematic_drone.wav", "position": "top_right"},
        ],
    })
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10, "hook_title": "Un moment tendu",
         "reason": "Le joueur perd une partie importante."},
        [{"word": "incroyable", "start": 1, "end": 2}],
        {"available_memes": ["123456.mp4"],
         "available_sfx": ["A_raucous_crowd_laughing.mp3", "cinematic_drone.wav"]},
        llm_client=client,
    )

    assert result["overlays"][0]["sfx_file"] == ""
    assert result["overlays"][0]["meme_file"] == ""
    assert result["overlays"][1]["sfx_file"] == "cinematic_drone.wav"
    messages = client.chat.completions.create.call_args.kwargs["messages"]
    user_payload = json.loads(messages[1]["content"])
    assert user_payload["clip_reason"] == "Le joueur perd une partie importante."
    assert "serious" in messages[0]["content"]
    assert "zéro overlay" in messages[0]["content"]


def test_funny_clip_keeps_matching_laughter_sfx():
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10, "hook_title": "La blague du clip"},
        [],
        {"available_memes": [], "available_sfx": ["crowd_laughing.mp3"]},
        llm_client=_fake_llm({
            "clip_tone": "funny",
            "overlays": [{"time": 1, "duration": 2, "meme_file": "", "search_meme_query": "",
                          "sfx_file": "crowd_laughing.mp3", "position": "bottom_right"}],
        }),
    )

    assert result["overlays"][0]["sfx_file"] == "crowd_laughing.mp3"


def test_asset_descriptions_are_sent_to_llm_and_override_opaque_filenames(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text(json.dumps({
        "memes": {"123.mp4": {"description": "Un joueur triste", "tone": "serious"}},
        "sfx": {"track.mp3": {"description": "Musique tendue", "tone": "serious"}},
    }), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    client = _fake_llm({"clip_tone": "serious", "overlays": [
        {"meme_file": "123.mp4", "sfx_file": "track.mp3"}]})
    result = pipeline.run_agent_2(
        {"start_time": 0, "end_time": 10}, [],
        {"available_memes": ["123.mp4"], "available_sfx": ["track.mp3"]},
        llm_client=client,
    )
    assert result["overlays"][0]["sfx_file"] == "track.mp3"
    payload = json.loads(client.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert payload["asset_descriptions"]["memes"]["123.mp4"]["description"] == "Un joueur triste"


def test_invalid_asset_descriptions_are_reported(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text('{"sfx": {"track.mp3": {"tone": "unknown"}}}', encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    with pytest.raises(ValueError, match="Description de média invalide"):
        pipeline.run_agent_2(
            {"start_time": 0, "end_time": 10}, [],
            {"available_memes": [], "available_sfx": []}, llm_client=_fake_llm({}),
        )


def test_plan_preview_disables_selected_effects_without_mutating_original(qt_app):
    plan = {"music_file": "music.mp3", "cuts_to_keep": [{"start": 0.0, "end": 10.0}], "overlays": [
        {"time": 1, "meme_file": "meme.mp4", "search_meme_query": "", "sfx_file": "laugh.mp3"},
        {"time": 4, "meme_file": "", "search_meme_query": "surprised cat", "sfx_file": "boom.mp3"},
    ]}
    dialog = desktop_app.PlanPreviewDialog("Clip", plan, "Bonjour")
    dialog.choices[0][0].setChecked(False)
    dialog.choices[1][1].setChecked(False)
    dialog.music_check.setChecked(False)
    selected = dialog.selected_plan()
    assert selected["overlays"][0]["meme_file"] == ""
    assert selected["overlays"][0]["sfx_file"] == "laugh.mp3"
    assert selected["overlays"][1]["search_meme_query"] == "surprised cat"
    assert selected["overlays"][1]["sfx_file"] == ""
    assert selected["music_file"] == ""
    assert plan["overlays"][0]["meme_file"] == "meme.mp4"
    assert plan["music_file"] == "music.mp3"
    dialog.close()


def test_worker_uses_the_reviewed_plan_before_rendering(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [
        {"word": "bonjour", "start": 0, "end": 0.5}])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [
        {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "hook_title": "Test", "viral_score": 8}])
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {"available_memes": [], "available_sfx": []})
    monkeypatch.setattr(pipeline, "MUSIC_DIR", tmp_path)
    (tmp_path / "serious.mp3").touch()
    def create_plan(clip, words, assets, **kwargs):
        assert assets["available_music"] == ["serious.mp3"]
        return {
            "cuts_to_keep": [{"start": 0, "end": 1}], "music_file": "serious.mp3",
            "overlays": [{"time": 0, "meme_file": "meme.mp4", "sfx_file": "sound.mp3"}],
        }
    monkeypatch.setattr(pipeline, "run_agent_2", create_plan)
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test-model",
        "mode": "normal", "preview_plan": True, "background_music": True,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    def review(title, plan, transcript):
        assert transcript == "bonjour"
        dialog = desktop_app.PlanPreviewDialog(title, plan, transcript)
        dialog.choices[0][0].setChecked(False)
        worker.submit_preview(dialog.selected_plan())
        dialog.close()
    worker.plan_preview.connect(review)
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert rendered[0][2]["overlays"][0]["meme_file"] == ""
    assert rendered[0][2]["music_file"] == "serious.mp3"
    saved = json.loads((tmp_path / "clip_01_plan.json").read_text(encoding="utf-8"))
    assert saved["overlays"][0]["meme_file"] == ""


def test_cancelling_plan_preview_stops_the_worker(tmp_path):
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {})
    worker.plan_preview.connect(lambda title, plan, transcript: worker.submit_preview(None))
    with pytest.raises(desktop_app.Cancelled):
        worker._review_plan("Clip", {}, "")


def test_preview_coordinates_worker_thread_and_dialog(window, tmp_path, monkeypatch):
    class PreviewWorker(desktop_app.Worker):
        def run(self):
            try:
                self.result = self._review_plan("Clip", {
                    "cuts_to_keep": [{"start": 0, "end": 1}],
                    "overlays": [{"time": 0, "meme_file": "meme.mp4"}],
                }, "bonjour")
            finally:
                self.finished.emit(True, "Terminé")

    def accept_without_meme(dialog):
        dialog.choices[0][0].setChecked(False)
        return desktop_app.QDialog.Accepted

    monkeypatch.setattr(desktop_app.PlanPreviewDialog, "exec", accept_without_meme)
    thread = QThread()
    worker = PreviewWorker(tmp_path / "video.mp4", None, {})
    worker.moveToThread(thread)
    window.worker = worker
    thread.started.connect(worker.run)
    worker.plan_preview.connect(window._show_plan_preview)
    worker.finished.connect(thread.quit)
    thread.start()
    try:
        deadline = time.monotonic() + 5
        while thread.isRunning() and time.monotonic() < deadline:
            QTest.qWait(20)
        assert not thread.isRunning()
        assert worker.result["overlays"][0]["meme_file"] == ""
    finally:
        worker.cancel()
        thread.quit()
        thread.wait(5000)
        window.worker = None


def test_new_options_are_disabled_by_default(window):
    assert not window.preview_plan.isChecked()
    assert not window.background_music.isChecked()


def test_llm_background_music_is_optional_and_must_match_tone(tmp_path, monkeypatch):
    descriptions = tmp_path / "descriptions.json"
    descriptions.write_text(json.dumps({
        "music": {"track.mp3": {"description": "Suspense discret", "tone": "serious"}}
    }), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ASSET_DESCRIPTIONS_PATH", descriptions)
    clip = {"start_time": 0, "end_time": 10}
    assets = {"available_memes": [], "available_sfx": [], "available_music": ["track.mp3"]}
    plan = {"clip_tone": "serious", "music_file": "track.mp3"}
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm(plan))
    assert result["music_file"] == "track.mp3"
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm({**plan, "clip_tone": "funny"}))
    assert result["music_file"] == ""
    result = pipeline.run_agent_2(clip, [], assets, llm_client=_fake_llm({**plan, "music_file": "../track.mp3"}))
    assert result["music_file"] == ""
    result = pipeline.run_agent_2(clip, [], {"available_memes": [], "available_sfx": []},
                                  llm_client=_fake_llm(plan))
    assert "music_file" not in result


def _fake_segments():
    word = MagicMock(word=" salut ", start=0.123, end=0.456)
    return [MagicMock(words=[word]), MagicMock(words=None)]


def test_whisper_uses_batched_pipeline_with_fast_options(monkeypatch):
    calls = {}

    class FakeBatched:
        def __init__(self, model):
            calls["model"] = model

        def transcribe(self, path, **kwargs):
            calls["kwargs"] = kwargs
            return _fake_segments(), None

    monkeypatch.setattr(pipeline, "BatchedInferencePipeline", FakeBatched)
    model = MagicMock()
    words = pipeline._transcribe_words(model, Path("v.mp4"), on_gpu=False)
    assert words == [{"word": "salut", "start": 0.12, "end": 0.46}]
    assert calls["model"] is model
    assert calls["kwargs"]["batch_size"] == 8 and calls["kwargs"]["beam_size"] == 1


def test_whisper_falls_back_to_standard_mode_with_vad(monkeypatch):
    class BrokenBatched:
        def __init__(self, model):
            raise RuntimeError("no batch")

    monkeypatch.setattr(pipeline, "BatchedInferencePipeline", BrokenBatched)
    model = MagicMock()
    model.transcribe.return_value = (_fake_segments(), None)
    words = pipeline._transcribe_words(model, Path("v.mp4"), on_gpu=True)
    assert [w["word"] for w in words] == ["salut"]
    kwargs = model.transcribe.call_args.kwargs
    assert kwargs["vad_filter"] is True and kwargs["beam_size"] == 1


def test_minimum_three_clips_even_without_potential():
    words = [{"word": "mot", "start": float(t), "end": t + 0.5} for t in range(0, 600, 2)]
    ai_clip = {"clip_id": "clip_01", "start_time": 100.0, "end_time": 140.0, "hook_title": "IA", "viral_score": 4.0}
    clips = pipeline.ensure_minimum_clips([ai_clip], words, [], 600.0)
    assert len(clips) == 3
    assert clips[0] is ai_clip
    assert len({c["clip_id"] for c in clips}) == 3
    spans = sorted((c["start_time"], c["end_time"]) for c in clips)
    assert all(a_end <= b_start for (_, a_end), (b_start, _) in zip(spans, spans[1:]))
    assert all(0 <= c["start_time"] and c["end_time"] <= 600 for c in clips)
    assert pipeline.ensure_minimum_clips(clips, words, [], 600.0) == clips
    assert len(pipeline.ensure_minimum_clips([], words, [], 600.0)) == 3


def test_minimum_clips_prefers_busy_windows_and_chat_peaks():
    words = [{"word": "x", "start": float(t), "end": t + 0.4} for t in range(300, 340)]
    peaks = [{"start_sec": 500.0, "end_sec": 520.0, "hype_score": 50}]
    clips = pipeline.ensure_minimum_clips([], words, peaks, 600.0, minimum=2)
    starts = [c["start_time"] for c in clips]
    assert any(s <= 340 and s + 35 >= 300 for s in starts)
    assert any(s <= 510 <= s + 35 for s in starts)


def test_subtitles_glue_elisions_back_to_the_previous_word(tmp_path):
    words = [{"word": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
             for i, w in enumerate(["raconte", "l", "'histoire", "j", "'ai", "dit"])]
    ass = tmp_path / "s.ass"
    pipeline.build_ass_subtitles(words, 0.0, 10.0, ass)
    text = ass.read_text(encoding="utf-8")
    assert "l'histoire" in text and "j'ai" in text and " 'histoire" not in text and " 'ai" not in text


def _ffmpeg_path():
    candidate = shutil.which("ffmpeg") or pipeline.FFMPEG
    return candidate if candidate and (shutil.which(candidate) or Path(candidate).exists()) else None


def test_render_normalizes_voice_to_platform_loudness(tmp_path, monkeypatch):
    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    monkeypatch.setattr(pipeline, "FFMPEG", ffmpeg)
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    video = tmp_path / "quiet.mp4"
    subprocess.run([
        ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=5",
        "-f", "lavfi", "-i", "sine=frequency=300:sample_rate=44100", "-af", "volume=-30dB", "-t", "8",
        "-c:v", "libx264", "-c:a", "aac", str(video),
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    output = tmp_path / "out.mp4"
    pipeline.render_clip_with_ffmpeg(video, {"clip_id": "c", "start_time": 0, "end_time": 8},
                                     {"cuts_to_keep": [{"start": 0, "end": 8}]}, [], output)
    report = subprocess.run([ffmpeg, "-hide_banner", "-i", str(output), "-af", "ebur128=peak=true", "-f", "null", "-"],
                            capture_output=True, text=True).stderr
    summary = report[report.rindex("Summary:"):]
    loudness = float(re.search(r"I:\s+(-?\d+\.\d+) LUFS", summary).group(1))
    true_peak = float(re.search(r"Peak:\s+(-?\d+\.\d+) dBFS", summary).group(1))
    assert -16.5 <= loudness <= -12.5
    assert true_peak <= -0.5


def test_camera_preview_draws_the_zone_on_a_real_video_frame(qt_app, tmp_path):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 1320, 800)
    assert dialog.canvas.pixmap().width() == 640 and dialog.frame is None

    ffmpeg = _ffmpeg_path()
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=320x180:rate=5", "-t", "2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    with_video = desktop_app.CameraPreviewDialog(None, video)
    with_video.update_preview(330, 280, 1320, 800)
    assert with_video.frame is not None and not with_video.canvas.pixmap().isNull()


@pytest.mark.parametrize(("destination", "expected"), [
    (QPoint(140, 130), (390, 360)),
    (QPoint(1, 1), (0, 0)),
    (QPoint(639, 359), (1590, 800)),
])
def test_camera_preview_drag_updates_and_clamps_position(qt_app, destination, expected):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 300, 300)
    dialog.show()
    qt_app.processEvents()
    QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(110, 110))
    QTest.mouseMove(dialog.canvas, destination)
    QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=destination)
    assert (dialog.region["cam_x"].value(), dialog.region["cam_y"].value()) == expected
    assert (dialog.region["cam_w"].value(), dialog.region["cam_h"].value()) == (330, 280)
    dialog.close()


def test_camera_preview_click_outside_does_not_drag(qt_app):
    dialog = desktop_app.CameraPreviewDialog(None, None)
    dialog.update_preview(330, 280, 300, 300)
    dialog.show()
    qt_app.processEvents()
    QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(10, 10))
    QTest.mouseMove(dialog.canvas, QPoint(140, 130))
    QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(140, 130))
    assert (dialog.region["cam_x"].value(), dialog.region["cam_y"].value()) == (300, 300)
    dialog.close()


def test_preview_saves_manual_camera_settings(window, monkeypatch, tmp_path):
    settings_file = tmp_path / "settings.json"
    monkeypatch.setattr(desktop_app, "SETTINGS_FILE", settings_file)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: json.loads(settings_file.read_text(encoding="utf-8")))
    desktop_app.save_settings({"provider": "Groq"})

    def accept_with_changes(dialog):
        dialog.show()
        QApplication.processEvents()
        QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(450, 276))
        QTest.mouseMove(dialog.canvas, QPoint(410, 216))
        QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(410, 216))
        return desktop_app.QDialog.Accepted

    monkeypatch.setattr(desktop_app.CameraPreviewDialog, "exec", accept_with_changes)
    window._show_camera_preview()
    saved = desktop_app.load_settings()
    assert saved["provider"] == "Groq"
    assert saved["cam_x"] == window.cam["cam_x"].value() == 1200
    assert saved["cam_y"] == window.cam["cam_y"].value() == 620
    assert not saved["auto_cam"] and not window.auto_cam.isChecked()


def test_preview_cancel_does_not_save_drag(window, monkeypatch):
    monkeypatch.setattr(desktop_app, "save_settings", lambda settings: pytest.fail("unexpected save"))

    def cancel_after_drag(dialog):
        dialog.show()
        QApplication.processEvents()
        QTest.mousePress(dialog.canvas, Qt.LeftButton, pos=QPoint(450, 276))
        QTest.mouseMove(dialog.canvas, QPoint(410, 216))
        QTest.mouseRelease(dialog.canvas, Qt.LeftButton, pos=QPoint(410, 216))
        return desktop_app.QDialog.Rejected

    monkeypatch.setattr(desktop_app.CameraPreviewDialog, "exec", cancel_after_drag)
    window._show_camera_preview()
    assert (window.cam["cam_x"].value(), window.cam["cam_y"].value()) == (1320, 800)
    assert window.auto_cam.isChecked()


def test_modes_hide_camera_settings(window):
    assert not window.cam_box.isHidden() and not window.game_box.isHidden()
    assert not window.lol_box.isHidden()
    window.mode.setCurrentIndex(1)
    assert window.cam_box.isHidden() and window.game_box.isHidden() and window.lol_box.isHidden()
    window.mode.setCurrentIndex(0)
    assert not window.cam_box.isHidden() and not window.game_box.isHidden() and not window.lol_box.isHidden()


def test_lol_capture_worker_surfaces_connection_errors(qt_app, tmp_path, monkeypatch):
    def fail(*args):
        raise OSError("API indisponible")
    monkeypatch.setattr(desktop_app.lol_events, "monitor_live_events", fail)
    worker = desktop_app.LiveEventWorker(tmp_path / "events.json")
    result = []
    worker.finished.connect(lambda ok, message: result.append((ok, message)))
    worker.run()
    assert result and result[0][0] is False and "API indisponible" in result[0][1]


def test_closing_window_stops_active_lol_capture(window, tmp_path, monkeypatch):
    entered = threading.Event()
    stopped = threading.Event()

    def monitor(path, stop, update):
        entered.set()
        if stop.wait(5):
            stopped.set()

    monkeypatch.setattr(desktop_app.lol_events, "monitor_live_events", monitor)
    worker = desktop_app.LiveEventWorker(tmp_path / "events.json")
    thread = QThread(window)
    worker.moveToThread(thread)
    thread.started.connect(worker.run)
    window.lol_worker, window.lol_thread = worker, thread
    thread.start()
    assert entered.wait(5)
    try:
        window.close()
        assert stopped.is_set()
        assert not thread.isRunning()
    finally:
        worker.stop()
        thread.quit()
        thread.wait(5000)


def test_cancel_editing_does_not_stop_lol_capture(window):
    window.worker = MagicMock()
    window.lol_worker = MagicMock()
    window.lol_thread = MagicMock()
    window.lol_thread.isRunning.return_value = True
    try:
        window._cancel()
        window.worker.cancel.assert_called_once()
        window.lol_worker.stop.assert_not_called()
    finally:
        window.worker = window.lol_worker = window.lol_thread = None


def test_normal_worker_does_not_require_camera(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_facecam", lambda *args: pytest.fail("camera detection called"))
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 1.0)
    clip = {"clip_id": "clip_01", "start_time": 0, "end_time": 1, "viral_score": 8}
    monkeypatch.setattr(pipeline, "run_agent_1", lambda *args, **kwargs: [clip])
    monkeypatch.setattr(pipeline, "run_agent_2", lambda *args, **kwargs: {
        "cuts_to_keep": [{"start": 0, "end": 1}]
    })
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args, **kwargs: rendered.append(kwargs))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "mode": "normal", "auto_cam": True, "provider": "Groq", "llm_key": "test-key",
        "giphy_key": "", "model": "test", "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert rendered == [{"mode": "normal"}]


def test_worker_uses_synchronized_game_events_and_keeps_fight(tmp_path, monkeypatch):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 35.0)
    events_path = tmp_path / "events.json"
    desktop_app.lol_events.save_events(events_path, [
        {"id": 1, "time": 254.3, "type": "kill", "assists": 2},
        {"id": 2, "time": 259.4, "type": "kill", "assists": 1},
    ])
    prompts = []
    def select(prompt, **kwargs):
        prompts.append(prompt)
        return [{"clip_id": "clip_01", "start_time": 0, "end_time": 10, "viral_score": 8}]
    monkeypatch.setattr(pipeline, "run_agent_1", select)
    monkeypatch.setattr(pipeline, "ensure_minimum_clips", lambda clips, *args: clips)
    monkeypatch.setattr(pipeline, "run_agent_2", lambda *args, **kwargs: {
        "cuts_to_keep": [{"start": 2, "end": 3}], "crossfades": [{"at_cut": 0}]
    })
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.webm", None, {
        "mode": "gaming", "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test",
        "cam_w": 330, "cam_h": 280, "cam_x": 1320, "cam_y": 800,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
        "lol_events_path": str(events_path), "lol_video_start": 238, "lol_visual": False,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert "16.3s : kill, 2 assistance(s)" in prompts[0]
    event_render = next(args for args in rendered if args[1].get("protected_game_event"))
    assert event_render[1]["start_time"] == 0
    assert event_render[1]["end_time"] == pytest.approx(29.4)
    assert event_render[2]["cuts_to_keep"] == [{"start": 0.0, "end": pytest.approx(29.4)}]
    assert event_render[2]["crossfades"] == []


@pytest.mark.parametrize(("action", "start"), [(100, 40), (30, 0)])
def test_gaming_action_keeps_available_minute_in_render(tmp_path, monkeypatch, action, start):
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: object())
    monkeypatch.setattr(pipeline, "WORK_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(pipeline, "detect_chat_peaks", lambda path: [])
    monkeypatch.setattr(pipeline, "transcribe_video", lambda *args: [])
    monkeypatch.setattr(pipeline, "get_video_duration", lambda path: 200.0)
    clip = {"clip_id": "clip_01", "start_time": action, "end_time": action + 10,
            "action_start_time": action, "viral_score": 8}
    agent_options = []
    def select(*args, **kwargs):
        agent_options.append(kwargs)
        return [clip]
    monkeypatch.setattr(pipeline, "run_agent_1", select)
    monkeypatch.setattr(pipeline, "ensure_minimum_clips", lambda clips, *args: clips)
    monkeypatch.setattr(pipeline, "run_agent_2", lambda *args, **kwargs: {
        "cuts_to_keep": [{"start": 10, "end": 11}], "crossfades": [{"at_cut": 0, "duration": 0.3}]
    })
    monkeypatch.setattr(pipeline, "get_available_assets", lambda: {})
    rendered = []
    monkeypatch.setattr(pipeline, "render_clip_with_ffmpeg", lambda *args: rendered.append(args))
    worker = desktop_app.Worker(tmp_path / "video.mp4", None, {
        "mode": "gaming", "provider": "Groq", "llm_key": "test-key", "giphy_key": "", "model": "test",
        "cam_w": 330, "cam_h": 280, "cam_x": 1320, "cam_y": 800,
        "whisper_size": "small", "device": "cpu", "cpu_threads": 1,
    })
    finished = []
    worker.finished.connect(lambda ok, message: finished.append((ok, message)))
    worker.run()
    assert finished == [(True, "Terminé !")]
    assert agent_options[0]["gaming_mode"] is True
    assert clip["start_time"] == start
    assert rendered[0][2]["cuts_to_keep"] == [{"start": 0.0, "end": action + 10 - start}]
    assert rendered[0][2]["crossfades"] == []


@pytest.mark.parametrize("action", [-1, 150, float("nan"), "invalide", True])
def test_gaming_action_rejects_invalid_timestamp(action):
    clip = {"start_time": 50, "end_time": 100, "action_start_time": action}
    with pytest.raises(ValueError, match="action gaming"):
        pipeline.preserve_gaming_action_context(clip, 120)


def test_gaming_action_limits_duration_and_keeps_context():
    clip = {"start_time": 10, "end_time": 500, "action_start_time": 300}
    pipeline.preserve_gaming_action_context(clip, 600)
    assert clip["start_time"] == 240
    assert clip["end_time"] == 420


def test_gaming_clip_without_action_is_limited_to_three_minutes():
    clip = {"start_time": 10, "end_time": 300}
    pipeline.preserve_gaming_action_context(clip, 600)
    assert clip["end_time"] == 190


def test_gameplay_crop_defaults_to_full_frame_and_is_clamped():
    crop = desktop_app.Worker._gameplay_crop
    assert crop({}) == "iw:ih:0:0"
    assert crop({"game_custom": True, "game_w": 960, "game_h": 540, "game_x": 480, "game_y": 270}) == \
        "iw*0.50000:ih*0.50000:iw*0.25000:ih*0.25000"
    w, h, x, y = (eval(part.replace("iw*", "").replace("ih*", "")) for part in
                  crop({"game_custom": True, "game_w": 1920, "game_h": 1080, "game_x": 1900, "game_y": 1070}).split(":"))
    assert x + w <= 1.0001 and y + h <= 1.0001 and w > 0 and h > 0


def test_video_height_and_unreadable_files(tmp_path):
    ffmpeg = _ffmpeg_path()
    bad = tmp_path / "bad.mp4"
    bad.write_bytes(b"not a video")
    assert pipeline.get_video_height(bad) == 1080
    if not ffmpeg:
        pytest.skip("FFmpeg indisponible")
    video = tmp_path / "v.mp4"
    subprocess.run([ffmpeg, "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=5", "-t", "1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(video)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert pipeline.get_video_height(video) == 360


def test_game_zone_fields_follow_the_custom_checkbox(window):
    assert not window.game_custom.isChecked()
    assert all(not sb.isEnabled() for sb in window.game.values())
    window.game_custom.setChecked(True)
    assert all(sb.isEnabled() for sb in window.game.values())
    cam, game = window._preview_regions()
    assert game == (1920, 1080, 0, 0) and len(cam) == 4


def test_progress_and_results_are_shown_in_the_window(window, tmp_path):
    window._update_progress(42)
    assert window.bar.value() == 42
    assert "42%" in window.progress_title.text()
    clip = tmp_path / "clip_01.mp4"
    window._add_result(str(clip))
    assert window.results.item(0).text() == "clip_01.mp4"
    assert window.results.item(0).data(256) == str(clip)
    assert not window.cancel_btn.isEnabled() and window.start_btn.isEnabled()


def test_retired_saved_model_falls_back_to_default(qt_app, monkeypatch):
    monkeypatch.setattr(desktop_app.QTimer, "singleShot", lambda *args: None)
    monkeypatch.setattr(desktop_app, "load_settings", lambda: {"provider": "OpenAI", "model": "gpt-4.1-nano"})
    win = desktop_app.MainWindow()
    assert win.model.currentText() == llm_providers.PROVIDERS["OpenAI"]["models"][0]
    assert "gpt-4.1-nano" not in llm_providers.PROVIDERS["OpenAI"]["models"]
    win.close()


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
    monkeypatch.setattr(desktop_app, "create_client", lambda *args: MagicMock())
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
    assert "DLL manquante" in capsys.readouterr().out


def test_ffmpeg_reports_missing_dll_without_an_alternative(tmp_path, monkeypatch):
    bundled = tmp_path / "bin" / "ffmpeg.exe"
    monkeypatch.setattr(pipeline, "_bundled_ffmpeg", bundled)
    monkeypatch.setattr(pipeline, "FFMPEG", str(bundled))
    monkeypatch.setattr(pipeline.shutil, "which", lambda name: None)
    monkeypatch.setattr(pipeline.subprocess, "run", lambda cmd, **kwargs:
                        subprocess.CompletedProcess(cmd, 0xC0000135, stderr=b""))
    with pytest.raises(RuntimeError, match="bibliothèque système est manquante"):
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
    monkeypatch.setattr(pipeline, "cv2", None)  # chemin de repli : couleur de peau
    cam = pipeline.detect_facecam(video, interval=1)
    assert cam is not None
    face_x, face_y = (x + 55) * 3, (y + 50) * 3
    assert cam["cam_x"] <= face_x <= cam["cam_x"] + cam["cam_w"]
    assert cam["cam_y"] <= face_y <= cam["cam_y"] + cam["cam_h"]


def test_stable_face_is_the_webcam_not_the_moving_game_faces():
    webcam = (575.0, 68.0, 23.0, 30.0, 0.9)
    detections = [[webcam, (100.0 + 40 * i, 150.0, 30.0, 30.0, 0.95)] for i in range(10)]
    assert pipeline.pick_stable_face(detections, 10, 640, 360) == (575.0, 68.0, 23.0, 30.0)
    moving_only = [[(30.0 * i, 20.0 * i, 30.0, 30.0, 0.9)] for i in range(10)]
    assert pipeline.pick_stable_face(moving_only, 10, 640, 360) is None
    assert pipeline.pick_stable_face([[webcam], [webcam]] + [[]] * 20, 22, 640, 360) is None


@pytest.mark.parametrize("face", [(575, 68, 23, 30), (0, 0, 40, 40), (600, 330, 40, 30), (200, 100, 400, 250)])
def test_camera_rect_stays_inside_the_frame_with_the_webcam_ratio(face):
    cam = pipeline._camera_rect_around_face(face, 640, 360)
    assert cam["cam_x"] >= 0 and cam["cam_y"] >= 0
    assert cam["cam_x"] + cam["cam_w"] <= 1920 and cam["cam_y"] + cam["cam_h"] <= 1080
    assert cam["cam_w"] / cam["cam_h"] == pytest.approx(1080 / 624, rel=0.03)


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
